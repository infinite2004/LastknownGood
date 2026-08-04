"""Firmware hashing and file filtering tests."""

import os
import tempfile

from app.domain.hashing import combined_hash, hash_firmware_tree, is_tracked_firmware_file, sha256_file


def test_extension_filter():
    assert is_tracked_firmware_file("sketch.ino")
    assert is_tracked_firmware_file("src/main.cpp")
    assert not is_tracked_firmware_file("photo.jpg")
    assert not is_tracked_firmware_file(".git/config.ini")
    assert not is_tracked_firmware_file("node_modules/pkg/index.json")


def test_tree_hashing_is_deterministic():
    with tempfile.TemporaryDirectory() as root:
        os.makedirs(os.path.join(root, "src"))
        with open(os.path.join(root, "src", "main.cpp"), "w") as f:
            f.write("int main(){}")
        with open(os.path.join(root, "notes.txt"), "w") as f:
            f.write("ignored")
        hashes = hash_firmware_tree(root)
        assert list(hashes) == ["src/main.cpp"]
        assert hashes["src/main.cpp"] == sha256_file(os.path.join(root, "src", "main.cpp"))
        assert combined_hash(hashes) == combined_hash(hash_firmware_tree(root))
