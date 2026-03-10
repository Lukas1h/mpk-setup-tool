#!/usr/bin/env python3

import subprocess
import sys
from pathlib import Path
import questionary
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
import time

console = Console()
APK_DIR = Path("apk")
DATA_DIR = Path("data")


def run(cmd, check=True):
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if check and result.returncode != 0:
        console.print(f"[red]Error:[/red] {result.stderr.strip()}")
        sys.exit(1)
    return result.stdout.strip()


def wait_for_user(message):
    answer = questionary.confirm(message, default=True).ask()
    if not answer:
        console.print("[yellow]Please run the script again when ready.[/yellow]")
        sys.exit(0)


def connect_adb(ip):
    console.print(f"[cyan]Connecting to {ip}...[/cyan]")
    with Progress(
        SpinnerColumn(),
        TextColumn("[bold cyan]Waiting for device..."),
        transient=True,
    ) as progress:
        progress.add_task("wait", total=None)
        run(f"adb connect {ip}")
        run("adb wait-for-device")
    name = run("adb shell getprop ro.product.model", check=False) or "Unknown Device"
    console.print(f"[green]Connected to {name}[/green]\n")
    return name


def install_apks():
    if not APK_DIR.exists() or not any(APK_DIR.glob("*.apk")):
        console.print("[yellow]No APK files found in the apk directory.[/yellow]")
        return

    for apk in sorted(APK_DIR.glob("*.apk")):
        package_name = apk.stem
        existing = run(f"adb shell pm list packages {package_name}", check=False)
        if f"package:{package_name}" in existing:
            console.print(f"[yellow]{apk.name} skipped (already installed).[/yellow]")
            continue

        console.print(f"[cyan]Installing {apk.name}...[/cyan]")
        output = run(f'adb install -r "{apk}"', check=False)
        if "Success" in output:
            console.print(f"[green]{apk.name} installed.[/green]")
        else:
            console.print(f"[red]{apk.name} failed to install.[/red]")


def remove_preinstalled_streaming_apps():
    console.print("[bold]Removing YouTube, Netflix, and Prime Video...[/bold]")
    packages = {
        "com.google.android.youtube.tv": "YouTube",
        "com.netflix.ninja": "Netflix",
        "com.amazon.amazonvideo.livingroom": "Prime Video",
    }

    for pkg, name in packages.items():
        console.print(f"[cyan]Removing {name} ({pkg})...[/cyan]")
        output = run(f"adb shell pm uninstall --user 0 {pkg}", check=False)
        if "Success" in output:
            console.print(f"[green]{name} removed for user 0.[/green]")
        elif "not installed for 0" in output:
            console.print(f"[yellow]{name} is already not installed for user 0.[/yellow]")
        else:
            console.print(f"[red]Failed to remove {name}: {output or 'unknown error'}[/red]")


def grant_permissions():
    console.print("[bold]Granting permissions to VLC and MaterialFiles apps...[/bold]")
    packages = {
        "org.videolan.vlc": "VLC",
        "me.zhanghai.android.files": "MaterialFiles",
        "com.saihgupr.btcontrol": "BTControl"
    }
    permissions = [
        "android.permission.MANAGE_EXTERNAL_STORAGE",
        "android.permission.BLUETOOTH_CONNECT"
        # "android.permission.READ_EXTERNAL_STORAGE",
        # "android.permission.WRITE_EXTERNAL_STORAGE"
    ]
    
    for pkg, name in packages.items():
        for perm in permissions:
            console.print(f"[cyan]Granting {perm} to {name} ({pkg})...[/cyan]")
            if perm == "android.permission.MANAGE_EXTERNAL_STORAGE":
                output = run(f"adb shell appops set {pkg} MANAGE_EXTERNAL_STORAGE allow", check=False)
                if output == "":
                    console.print(f"[green]AppOp MANAGE_EXTERNAL_STORAGE allowed for {name}.[/green]")
                else:
                    console.print(f"[red]Failed to set MANAGE_EXTERNAL_STORAGE AppOp for {name}: {output}[/red]")
            else:
                output = run(f"adb shell pm grant {pkg} {perm}", check=False)
                if output == "":
                    console.print(f"[green]Permission {perm} granted to {name}.[/green]")
                else:
                    console.print(f"[red]Failed to grant {perm} to {name}: {output}[/red]")



def set_default_media_player():
    console.print("[cyan]Setting VLC as default media player...[/cyan]")
    """
    1. adb shell am start -a android.intent.action.VIEW -d "content:///sdcard/temp_dummy.mp4" -t "video/mp4"

    """

def disable_old_launcher():
    console.print("[cyan]Disabling old launchers...[/cyan]")
    run("adb shell pm disable-user --user 0 com.google.android.apps.tv.launcherx")
    run("adb shell pm disable-user --user 0 com.google.android.tungsten.setupwraith")
    console.print("[green]Old launchers disabled.[/green]")


def restore_data():
    ab_files = list(DATA_DIR.glob("*.ab"))
    if not ab_files:
        console.print("[yellow]No backup files found.[/yellow]")
        return

    for ab_file in ab_files:
        console.print(
            f"[bold cyan]Restoring {ab_file.name}.[/bold cyan]\n"
        )

        # Start adb restore without waiting for it to finish
        restore_process = subprocess.Popen(
            f'adb restore "{ab_file}"',
            shell=True
        )
        time.sleep(0.1)

        console.print("[cyan]Automating navigation to 'RESTORE MY DATA'...[/cyan]")
        run("adb shell input keyevent KEYCODE_DPAD_RIGHT")
        time.sleep(0.1)

        for i in range(2):
            console.print(f"[cyan]Pressing DPAD_DOWN and DPAD_RIGHT ({i+1}/2)...[/cyan]")
            run("adb shell input keyevent KEYCODE_DPAD_DOWN")
            time.sleep(0.1)
            run("adb shell input keyevent KEYCODE_DPAD_RIGHT")
            time.sleep(0.1)

        console.print("[cyan]Pressing DPAD_CENTER to select...[/cyan]")
        run("adb shell input keyevent KEYCODE_DPAD_CENTER")
        time.sleep(0.1)

        # Wait for restore process to complete before continuing
        # restore_process.wait()
        console.print("[green]Restore process finished.[/green]\n")

def disable_adb():
    subprocess.run("adb shell settings put global adb_enabled 0", shell=True, capture_output=True, text=True)

def setup_vlc():
    console.print("[cyan]Launching VLC...[/cyan]")
    run("adb shell monkey -p org.videolan.vlc -c android.intent.category.LAUNCHER 1")
    time.sleep(2)

    for i in range(3):
        console.print(f"[cyan]Pressing select button ({i+1}/3)...[/cyan]")
        run("adb shell input keyevent KEYCODE_DPAD_CENTER")

    console.print("[cyan]Returning to home screen...[/cyan]")
    run("adb shell input keyevent KEYCODE_HOME")



def main():
    console.clear()
    console.print(Panel.fit(
        "[bold magenta]Mobile Projector Kit Setup Tool[/bold magenta]\n"
        "Automated provisioning tool",
        border_style="magenta"
    ))

    console.print("\n[bold]Step 1:[/bold] Enable ADB on the projector.")
    wait_for_user("ADB enabled?")

    console.print("\n[bold]Step 2:[/bold] Connect to the projector.")
    ip = questionary.text("Enter projector IP address:").ask()
    device_name = connect_adb(ip)

    console.print("\n[bold]Step 3:[/bold] Installing APKs...")
    install_apks()

    console.print("\n[bold]Step 4:[/bold] Removing preinstalled streaming apps...")
    remove_preinstalled_streaming_apps()

    console.print("\n[bold]Step 5:[/bold] Granting permissions to apps...")
    grant_permissions()

    console.print("\n[bold]Step 6:[/bold] Setting default media player to VLC...")
    set_default_media_player()

    console.print("\n[bold]Step 7:[/bold] Disabling old launcher...")
    disable_old_launcher()

    console.print("\n[bold]Step 8:[/bold] Restoring backup data...")
    restore_data()

    console.print("\n[bold]Step 9:[/bold] Launching VLC and performing setup actions...")
    setup_vlc()

    console.print("\n[bold]Step 10:[/bold] Disabling ADB.")
    disable_adb()

    console.print("\n[bold green]Setup Complete. Please reboot the device.[/bold green]")


if __name__ == "__main__":
    main()
