#!/usr/bin/env python3
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
APP = DIST / "Aether.app"
TEMP_DMG = DIST / "temp_rw.dmg"
FINAL_DMG = ROOT / "Aether.dmg"
VOLUME_NAME = "Aether"
MOUNT_DIR = Path(f"/Volumes/{VOLUME_NAME}")
BG_ASSETS = ROOT / "build" / "dmg_assets"
BG_TIFF = BG_ASSETS / "background.tiff"
BG_PNG = BG_ASSETS / "background.png"
ICNS = ROOT / "Aether.icns"

def run(cmd, check=True):
    print("Running:", " ".join(str(c) for c in cmd))
    return subprocess.run(cmd, check=check, text=True, capture_output=True)

def main():
    if not APP.exists():
        sys.exit(f"Error: {APP} no existe. Compila primero la app con PyInstaller.")

    # 1. Ensure high-resolution DMG background assets are generated
    if not BG_TIFF.exists() or not BG_PNG.exists():
        print("Generando assets gráficos del fondo del instalador...")
        bg_script = ROOT / "tools" / "make_dmg_background.py"
        run([sys.executable, str(bg_script)])

    # 2. Ad-hoc sign the app bundle so Gatekeeper / macOS runs it smoothly
    print("Firmando Aether.app ad-hoc...")
    subprocess.run(["codesign", "--force", "--deep", "--sign", "-", str(APP)], check=False)

    # 3. Clean up previous artifacts
    if TEMP_DMG.exists():
        TEMP_DMG.unlink()
    if FINAL_DMG.exists():
        FINAL_DMG.unlink()

    # Unmount previous mount if still mounted
    if MOUNT_DIR.exists():
        print(f"Desmontando {MOUNT_DIR}...")
        subprocess.run(["hdiutil", "detach", str(MOUNT_DIR), "-force"], check=False)
        time.sleep(1)

    # 4. Create read/write temporary sparse disk image
    print("Creando imagen de disco temporal...")
    run(["hdiutil", "create", "-size", "650m", "-fs", "HFS+", "-volname", VOLUME_NAME, str(TEMP_DMG)])

    # 5. Mount temporary disk
    print("Montando disco temporal...")
    mount_res = run(["hdiutil", "attach", str(TEMP_DMG), "-noautoopen", "-mountpoint", str(MOUNT_DIR)])
    print(mount_res.stdout)

    try:
        # 6. Copy Aether.app into the disk image
        print("Copiando Aether.app a la imagen de disco...")
        run(["cp", "-R", str(APP), str(MOUNT_DIR / "Aether.app")])

        # 7. Create symlink to /Applications
        print("Creando enlace a /Applications...")
        os.symlink("/Applications", str(MOUNT_DIR / "Applications"))

        # 8. Set custom volume icon
        if ICNS.exists():
            print("Configurando icono de volumen...")
            shutil.copy2(ICNS, MOUNT_DIR / ".VolumeIcon.icns")
            subprocess.run(["SetFile", "-a", "C", str(MOUNT_DIR)], check=False)
            subprocess.run(["SetFile", "-a", "V", str(MOUNT_DIR / ".VolumeIcon.icns")], check=False)

        # 9. Copy background graphics into hidden .background directory
        print("Copiando fondo personalizado Retina...")
        bg_dir = MOUNT_DIR / ".background"
        bg_dir.mkdir(exist_ok=True)
        if BG_TIFF.exists():
            shutil.copy2(BG_TIFF, bg_dir / "background.tiff")
        if BG_PNG.exists():
            shutil.copy2(BG_PNG, bg_dir / "background.png")
        subprocess.run(["SetFile", "-a", "V", str(bg_dir)], check=False)

        # 10. Configure Finder view via AppleScript
        print("Configurando vista de Finder mediante AppleScript...")
        applescript = f'''
        tell application "Finder"
            tell disk "{VOLUME_NAME}"
                open
                set current view of container window to icon view
                set toolbar visible of container window to false
                set statusbar visible of container window to false
                set the bounds of container window to {{200, 150, 860, 590}}
                set theViewOptions to the icon view options of container window
                set icon size of theViewOptions to 96
                set arrangement of theViewOptions to not arranged
                try
                    set background picture of theViewOptions to file ".background:background.tiff"
                on error
                    try
                        set background picture of theViewOptions to file ".background:background.png"
                    end try
                end try
                set position of item "Aether.app" of container window to {{180, 195}}
                set position of item "Applications" of container window to {{480, 195}}
                close
                open
                update without registering applications
                delay 1
            end tell
        end tell
        '''
        script_proc = subprocess.run(["osascript", "-e", applescript], capture_output=True, text=True)
        if script_proc.returncode != 0:
            print("Aviso de AppleScript:", script_proc.stderr)
        else:
            print("AppleScript ejecutado con éxito.")

        time.sleep(2)
        subprocess.run(["sync"])

    finally:
        # 11. Unmount disk
        print("Desmontando disco...")
        for attempt in range(5):
            res = subprocess.run(["hdiutil", "detach", str(MOUNT_DIR), "-force"], capture_output=True, text=True)
            if res.returncode == 0:
                print("Desmontado exitosamente.")
                break
            time.sleep(2)

    # 12. Convert to compressed read-only UDZO image
    print("Convirtiendo a formato comprimido UDZO final...")
    run([
        "hdiutil", "convert", str(TEMP_DMG),
        "-format", "UDZO",
        "-imagekey", "zlib-level=9",
        "-o", str(FINAL_DMG)
    ])

    if TEMP_DMG.exists():
        TEMP_DMG.unlink()

    print(f"\n✨ ¡Instalador completado exitosamente!")
    print(f"📦 DMG generado en: {FINAL_DMG}")
    size_mb = FINAL_DMG.stat().st_size / (1024 * 1024)
    print(f"📊 Tamaño final: {size_mb:.1f} MB")

if __name__ == "__main__":
    main()
