"""Downloads the models once, at fixed versions, and checks them. Run: get_model.py"""
import hashlib
import os
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
from huggingface_hub import snapshot_download

from home import MODELS

# Each model is one fixed revision. Its files carry the publisher's checksums at that revision:
# SHA-256 (64 characters) for large files, git's blob id (40 characters) for the rest.
SPEECH = ("small", "Systran/faster-whisper-small", "536b0662742c02347bc0e980a01041f333bce120",
          {"model.bin": "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671",
           "config.json": "e5047537059bd8f182d9ca64c470201585015187",
           "tokenizer.json": "7818adb6de9fa3064d3ff81226fdd675be1f6344",
           "vocabulary.txt": "c9074644d9d1205686f16d411564729461324b75"})
# Optional, from the app's Preferences: a bigger speech model that makes fewer mistakes.
BETTER = ("large-v3-turbo", "mobiuslabsgmbh/faster-whisper-large-v3-turbo",
          "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf",
          {"model.bin": "e76620f83d5f5b69efd3d87e3dc180c1bd21df9fbebacfd4335e5e1efcc018da",
           "config.json": "0351d1d6870005e865747b781b5d7c23ea0459cd",
           "tokenizer.json": "17456db595adc78a973f97d69d8cb50bc87c0b1c",
           "vocabulary.json": "0adcd01e7c237205d593b707e66dd5d7bc785d2d",
           "preprocessor_config.json": "931c77a740890c46365c7ae0c9d350ba3cca908f"})
# Reads Chinese, Japanese and English text on screen (PaddlePaddle, Apache-2.0).
SCREEN = ("ocr", "PaddlePaddle/PP-OCRv5_mobile_rec_onnx", "ed152b8b495f84de93cda5709d768548a9127622",
          {"inference.onnx": "da72dc72ca4dc220df0dfde68c1dedc31c58d3e76a25871122e5056227d50092",
           "inference.yml": "176f6d552a120e6fa0a812089fb36c1bb983ce28"})
# Every translation but English to Indonesian: M2M100 418M (Meta, MIT), in a smaller form that
# a Hugging Face user made. It is not Meta's own upload.
MANY = ("m2m100", "gn64/M2M100_418M_CTranslate2", "18e406c615ef2991fa74d53734bf66b0a6b10cb4",
        {"model.bin": "a1826980fc5c037e69c7ac94fcb56c03001a66f380eb71863cc0a3879e71421b",
         "sentencepiece.bpe.model": "d8f7c76ed2a5e0822be39f0a4f95a55eb19c78f4593ce609e2edbc2aea4d380a",
         "config.json": "8bd04aedb22d96036248d689d6dade821fb05876",
         "shared_vocabulary.json": "7fbe484413e3a8b90e20dade34d3519a8a324255"})

# English to Indonesian. The publisher gives no checksum, so this is the one recorded on 2026-12-13.
TRANSLATOR = "https://argos-net.com/v1/translate-en_id-1_9.argosmodel"
TRANSLATOR_SHA256 = "fe5773201222806cfc802a094c5758ada6c25e10dbdd306d0c46bf200aac25fd"
# Only these are taken out of the package. It also holds a file that could run code, which stays in.
TAKEN = ["bpe.model", "model/config.json", "model/model.bin", "model/shared_vocabulary.json"]


def needed():
    """Every file the app cannot work without. The bigger speech model is optional."""
    files = [MODELS / name / file for name, _, _, listed in (SPEECH, SCREEN, MANY) for file in listed]
    return files + [MODELS / "ocr" / "letters.txt"] + [MODELS / "en-id" / name for name in TAKEN]


def ready():
    """Whether they are all here and have passed their check: "checked" is written only after that."""
    return (MODELS / "checked").is_file() and all(path.is_file() for path in needed())


def digest(path, total):
    with open(path, "rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            total.update(block)
    return total.hexdigest()


def checksum(path, expected):
    if len(expected) == 64:
        return digest(path, hashlib.sha256())
    return digest(path, hashlib.sha1(b"blob %d\0" % path.stat().st_size))


def get(name, repo, revision, files):
    folder = MODELS / name
    (folder / "checked").unlink(missing_ok=True)  # until the files that are there now have passed
    snapshot_download(repo, revision=revision, local_dir=folder, allow_patterns=list(files), token=False)
    wrong = [file for file, expected in files.items() if checksum(folder / file, expected) != expected]
    if wrong:
        for file in wrong:  # so the app cannot pick up a file that failed
            (folder / file).unlink()
        sys.exit(f"The model in {folder} failed its check and these files were deleted: " + ", ".join(wrong))
    (folder / "checked").write_text("Passed its check.\n", encoding="utf-8")
    return folder


def write_letters(folder):
    """The list of characters the screen model can read, one a line, as the screen reader wants it."""
    import yaml
    settings = yaml.safe_load((folder / "inference.yml").read_text(encoding="utf-8"))
    letters = settings["PostProcess"]["character_dict"]
    (folder / "letters.txt").write_bytes("\n".join(letters).encode("utf-8"))


def get_translator():
    target = MODELS / "en-id"
    if all((target / name).is_file() for name in TAKEN):
        return target
    MODELS.mkdir(parents=True, exist_ok=True)
    package = MODELS / "en-id.download"
    request = urllib.request.Request(TRANSLATOR, headers={"User-Agent": "crumbnote"})
    with urllib.request.urlopen(request, timeout=600) as reply:
        with open(package, "wb") as file:  # written as it arrives, so the window can show how far it is
            shutil.copyfileobj(reply, file)
    if digest(package, hashlib.sha256()) != TRANSLATOR_SHA256:
        package.unlink()
        sys.exit("The translation model failed its check and was deleted.")
    unpack(package, target)
    package.unlink()
    return target


def unpack(package, target):
    """Takes the files out of the package. Each gets its name only once it is whole."""
    with zipfile.ZipFile(package) as archive:
        for name in TAKEN:
            part = target / (name + ".part")
            part.parent.mkdir(parents=True, exist_ok=True)
            part.write_bytes(archive.read("translate-en_id-1_9/" + name))
            part.replace(target / name)


def main():
    if sys.argv[1:] == ["better-speech"]:
        print("Bigger speech model ready and checked:", get(*BETTER))
        return
    print("Speech model ready and checked:", get(*SPEECH))
    screen = get(*SCREEN)
    write_letters(screen)
    print("Screen text model ready and checked:", screen)
    print("English translation model ready and checked:", get_translator())
    print("Many-language translation model ready and checked:", get(*MANY))
    (MODELS / "checked").write_text("Every model passed its check.\n", encoding="utf-8")


if __name__ == "__main__":
    main()
