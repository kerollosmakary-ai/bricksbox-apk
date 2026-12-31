import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path("/root/bricksbox-apk")
SRC = ROOT / "app/src/main"
OUT = ROOT / "build"
TOOLCHAIN = Path("/root/.android-toolchain")

def require_file(path: Path) -> None:
    if not path.is_file():
        print(f"MISSING: {path}", file=sys.stderr)
        sys.exit(1)

def run(cmd: list[str], cwd: Path | None = None) -> None:
    print("+", " ".join(cmd))
    subprocess.run(cmd, cwd=cwd, check=True)

def main() -> None:
    require_file(SRC / "AndroidManifest.xml")
    require_file(SRC / "assets/index.html")
    android_jar = TOOLCHAIN / "android.jar"
    d8_jar = TOOLCHAIN / "d8.jar"
    apksigner_jar = TOOLCHAIN / "apksigner.jar"

    for tool in ("aapt2", "kotlinc", "java", "zip"):
        if shutil.which(tool) is None:
            print(f"MISSING TOOL IN PATH: {tool}", file=sys.stderr)
            sys.exit(1)
    require_file(android_jar)
    require_file(d8_jar)

    if OUT.exists():
        shutil.rmtree(OUT)
    for sub in ("flat", "gen", "classes", "dex"):
        (OUT / sub).mkdir(parents=True, exist_ok=True)

    flat_files = []
    if any(p.is_file() for p in (SRC / "res").rglob("*")):
        run(["aapt2", "compile", "--dir", str(SRC / "res"), "-o", str(OUT / "flat")])
        flat_files = [str(p) for p in (OUT / "flat").glob("*.flat")]

    run([
        "aapt2", "link",
        "-o", str(OUT / "resources.apk"),
        "-I", str(android_jar),
        "--manifest", str(SRC / "AndroidManifest.xml"),
        "--java", str(OUT / "gen"),
        "-A", str(SRC / "assets"),
        *flat_files,
    ])

    kt_files = [str(p) for p in (SRC / "java").rglob("*.kt")] + [str(p) for p in (OUT / "gen").rglob("*.java")]
    run(["kotlinc", *kt_files, "-cp", str(android_jar), "-d", str(OUT / "classes")])

    class_files = [str(p) for p in (OUT / "classes").rglob("*.class")]
    run([
        "java", "-cp", str(d8_jar), "com.android.tools.r8.D8",
        "--output", str(OUT / "dex"),
        "--lib", str(android_jar),
        *class_files,
    ])

    unsigned_apk = OUT / "unsigned.apk"
    shutil.copy2(OUT / "resources.apk", unsigned_apk)
    run(["zip", "-q", str(unsigned_apk), "classes.dex"], cwd=OUT / "dex")

    if apksigner_jar.is_file():
        ks = TOOLCHAIN / "debug.keystore"
        if not ks.is_file():
            run([
                "keytool", "-genkeypair", "-v",
                "-keystore", str(ks), "-storepass", "android",
                "-alias", "androiddebugkey", "-keypass", "android",
                "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000",
                "-dname", "CN=Android Debug,O=Android,C=US",
            ])
        signed_apk = OUT / "BRICKSBOX-debug.apk"
        run([
            "java", "-jar", str(apksigner_jar), "sign",
            "--ks", str(ks), "--ks-pass", "pass:android",
            "--out", str(signed_apk), str(unsigned_apk),
        ])
        print(f"SIGNED APK: {signed_apk}")
    else:
        print(f"UNSIGNED APK: {unsigned_apk}")

if __name__ == "__main__":
    main()
