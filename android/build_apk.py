#!/usr/bin/env python3
"""Compila e assina o APK standalone FireStick_Controle.apk sem Gradle/Android Studio."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from gen_stubs import materialize as materialize_stubs

ROOT = Path(__file__).resolve().parent
SRC_DIR = ROOT / "src" / "com" / "beet" / "firestickremote"
MANIFEST = ROOT / "AndroidManifest.xml"
TOOLS_DIR = ROOT / "tools"
BUILD_DIR = ROOT / "build"

DX_JAR = TOOLS_DIR / "dx.jar"
FW_STUB_APK = TOOLS_DIR / "framework_stub.apk"
ECJ_JAR = Path("/usr/share/java/eclipse-jdt-core-compiler-batch.jar")
DALVIKVM = Path("/apex/com.android.art/bin/dalvikvm64")

ICON_SVG = ROOT.parent / "assets" / "app-firestick.svg"
KEY_DIR = Path.home() / ".config" / "firestick-remote"
KEY_PK8 = KEY_DIR / "apk_release.pk8"
KEY_CERT = KEY_DIR / "apk_release.x509.pem"

OUTPUT_APK = BUILD_DIR / "FireStick_Controle.apk"
DOWNLOAD_APK = BUILD_DIR / "FireStick_Controle_dist.apk"

DENSITIES = {
    "mdpi": 48,
    "hdpi": 72,
    "xhdpi": 96,
    "xxhdpi": 144,
    "xxxhdpi": 192,
}


def run_step(label: str, cmd: list[str], env: dict[str, str] | None = None) -> None:
    print(f"[{label}] {' '.join(str(c) for c in cmd)}")
    proc = subprocess.run(cmd, env=env, text=True, capture_output=True)
    if proc.stdout.strip():
        print(proc.stdout.strip())
    if proc.returncode != 0:
        if proc.stderr.strip():
            print(proc.stderr.strip())
        raise RuntimeError(f"Falha na etapa '{label}' (codigo {proc.returncode})")


def ensure_framework_stub() -> None:
    if FW_STUB_APK.exists() and FW_STUB_APK.stat().st_size > 1024:
        return
    TOOLS_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="fwstub_") as tmp:
        td = Path(tmp)
        values_dir = td / "res" / "values"
        values_dir.mkdir(parents=True, exist_ok=True)
        (td / "AndroidManifest.xml").write_text(
            '<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="android" />\n',
            encoding="utf-8",
        )
        (values_dir / "attrs.xml").write_text(
            """<resources>
    <attr name="theme" format="reference" />
    <attr name="label" format="string|reference" />
    <attr name="icon" format="reference" />
    <attr name="name" format="string" />
    <attr name="exported" format="boolean" />
    <attr name="minSdkVersion" format="integer|string" />
    <attr name="versionCode" format="integer" />
    <attr name="versionName" format="string" />
    <attr name="windowSoftInputMode">
        <flag name="stateUnspecified" value="0" />
        <flag name="stateUnchanged" value="1" />
        <flag name="stateHidden" value="2" />
        <flag name="stateAlwaysHidden" value="3" />
        <flag name="stateVisible" value="4" />
        <flag name="stateAlwaysVisible" value="5" />
        <flag name="adjustUnspecified" value="0x00" />
        <flag name="adjustResize" value="0x10" />
        <flag name="adjustPan" value="0x20" />
        <flag name="adjustNothing" value="0x30" />
    </attr>
    <attr name="targetSdkVersion" format="integer|string" />
    <attr name="allowBackup" format="boolean" />
    <style name="Theme.DeviceDefault.NoActionBar" parent="" />
</resources>
""",
            encoding="utf-8",
        )
        (values_dir / "public.xml").write_text(
            """<resources>
    <public type="attr" name="theme" id="0x01010000" />
    <public type="attr" name="label" id="0x01010001" />
    <public type="attr" name="icon" id="0x01010002" />
    <public type="attr" name="name" id="0x01010003" />
    <public type="attr" name="exported" id="0x01010010" />
    <public type="attr" name="minSdkVersion" id="0x0101020c" />
    <public type="attr" name="versionCode" id="0x0101021b" />
    <public type="attr" name="versionName" id="0x0101021c" />
    <public type="attr" name="windowSoftInputMode" id="0x0101022b" />
    <public type="attr" name="targetSdkVersion" id="0x01010270" />
    <public type="attr" name="allowBackup" id="0x01010280" />
    <public type="style" name="Theme.DeviceDefault.NoActionBar" id="0x01030129" />
</resources>
""",
            encoding="utf-8",
        )
        run_step(
            "framework_stub",
            [
                "aapt",
                "package",
                "-f",
                "-x",
                "-M",
                str(td / "AndroidManifest.xml"),
                "-S",
                str(td / "res"),
                "-F",
                str(FW_STUB_APK),
            ],
        )


def render_icons(res_dir: Path) -> None:
    import gi

    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf

    if not ICON_SVG.exists():
        raise FileNotFoundError(f"Icone SVG nao encontrado: {ICON_SVG}")
    for density, px in DENSITIES.items():
        out_dir = res_dir / f"drawable-{density}"
        out_dir.mkdir(parents=True, exist_ok=True)
        pb = GdkPixbuf.Pixbuf.new_from_file_at_size(str(ICON_SVG), px, px)
        pb.savev(str(out_dir / "ic_launcher.png"), "png", [], [])
    print(f"[icons] PNGs gerados para {', '.join(DENSITIES.keys())}")


def ensure_signing_keypair() -> None:
    if KEY_PK8.exists() and KEY_CERT.exists():
        return
    KEY_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="apkkey_") as tmp:
        priv_pem = Path(tmp) / "priv.pem"
        run_step(
            "gen_rsa",
            [
                "openssl",
                "genpkey",
                "-algorithm",
                "RSA",
                "-pkeyopt",
                "rsa_keygen_bits:2048",
                "-out",
                str(priv_pem),
            ],
        )
        run_step(
            "gen_cert",
            [
                "openssl",
                "req",
                "-new",
                "-x509",
                "-key",
                str(priv_pem),
                "-out",
                str(KEY_CERT),
                "-days",
                "3650",
                "-subj",
                "/CN=FireStickControle/O=Beet/C=BR",
            ],
        )
        run_step(
            "pkcs8",
            [
                "openssl",
                "pkcs8",
                "-topk8",
                "-nocrypt",
                "-in",
                str(priv_pem),
                "-outform",
                "DER",
                "-out",
                str(KEY_PK8),
            ],
        )
    os.chmod(KEY_PK8, 0o600)
    os.chmod(KEY_CERT, 0o644)
    print(f"[signing_key] Chave local gerada em {KEY_DIR}")


def main() -> None:
    for req in (DX_JAR, ECJ_JAR, DALVIKVM, MANIFEST):
        if not req.exists():
            raise FileNotFoundError(f"Arquivo obrigatorio ausente: {req}")

    if BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR)
    res_dir = BUILD_DIR / "res"
    gen_dir = BUILD_DIR / "gen"
    stub_cls = BUILD_DIR / "stub_cls"
    app_cls = BUILD_DIR / "app_cls"
    for d in (res_dir, gen_dir, stub_cls, app_cls):
        d.mkdir(parents=True, exist_ok=True)

    ensure_framework_stub()
    render_icons(res_dir)

    compiled_res = BUILD_DIR / "compiled_res.zip"
    linked_apk = BUILD_DIR / "res_linked.apk"
    run_step("aapt2_compile", ["aapt2", "compile", "--dir", str(res_dir), "-o", str(compiled_res)])
    run_step(
        "aapt2_link",
        [
            "aapt2",
            "link",
            "-I",
            str(FW_STUB_APK),
            "--manifest",
            str(MANIFEST),
            "-o",
            str(linked_apk),
            str(compiled_res),
            "--java",
            str(gen_dir),
        ],
    )

    stub_files = materialize_stubs()
    run_step(
        "ecj_stubs",
        ["java", "-cp", str(ECJ_JAR), "org.eclipse.jdt.internal.compiler.batch.Main", "-1.7", "-d", str(stub_cls)]
        + [str(p) for p in stub_files],
    )

    app_sources = sorted(SRC_DIR.glob("*.java")) + sorted(gen_dir.rglob("*.java"))
    run_step(
        "ecj_app",
        [
            "java",
            "-cp",
            str(ECJ_JAR),
            "org.eclipse.jdt.internal.compiler.batch.Main",
            "-1.7",
            "-classpath",
            str(stub_cls),
            "-d",
            str(app_cls),
        ]
        + [str(p) for p in app_sources],
    )

    dex_file = BUILD_DIR / "classes.dex"
    dex_env = os.environ.copy()
    dex_env["ANDROID_DATA"] = str(BUILD_DIR)
    run_step(
        "dx",
        [
            str(DALVIKVM),
            "-cp",
            str(DX_JAR),
            "dx.dx.command.Main",
            "--dex",
            f"--output={dex_file}",
            str(app_cls),
        ],
        env=dex_env,
    )

    unaligned = BUILD_DIR / "unaligned.apk"
    shutil.copy2(linked_apk, unaligned)
    with zipfile.ZipFile(unaligned, "a", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(dex_file, "classes.dex")

    aligned = BUILD_DIR / "aligned.apk"
    run_step("zipalign", ["zipalign", "-f", "-p", "4", str(unaligned), str(aligned)])

    ensure_signing_keypair()
    run_step(
        "apksigner",
        [
            "apksigner",
            "sign",
            "--key",
            str(KEY_PK8),
            "--cert",
            str(KEY_CERT),
            "--out",
            str(OUTPUT_APK),
            str(aligned),
        ],
    )
    run_step("verify", ["apksigner", "verify", "--verbose", str(OUTPUT_APK)])

    if DOWNLOAD_APK.parent.exists():
        shutil.copy2(OUTPUT_APK, DOWNLOAD_APK)
        print(f"[output] APK copiado para {DOWNLOAD_APK}")
    print(f"[done] APK pronto: {OUTPUT_APK} ({OUTPUT_APK.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
