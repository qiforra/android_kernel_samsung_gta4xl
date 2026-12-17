#!/usr/bin/env python3
"""Repack a stock boot.img with a freshly built kernel.

Keeps the stock boot header fields (cmdline, os version, dtb, ramdisk) and
rebuilds the AVB footer for the boot partition using the descriptor from the
stock image, so the result is accepted by LineageOS's own vbmeta.
"""
import argparse
import os
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


def unpack_stock(boot_img, outdir):
    os.makedirs(outdir, exist_ok=True)
    subprocess.run(
        [
            sys.executable,
            os.path.join(HERE, "unpack_bootimg.py"),
            "--boot_img",
            boot_img,
            "--out",
            outdir,
        ],
        check=True,
    )
    return outdir


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stock", required=True, help="stock boot.img")
    ap.add_argument("--kernel", required=True, help="newly built arch/arm64/boot/Image")
    ap.add_argument("--output", required=True, help="output boot image")
    ap.add_argument("--mkbootimg", default=os.path.join(HERE, "mkbootimg.py"))
    ap.add_argument("--avbtool", default=os.path.join(HERE, "avbtool.py"))
    args = ap.parse_args()

    workdir = tempfile.mkdtemp(prefix="bootimg-")
    try:
        unpack_stock(args.stock, workdir)
        ramdisk = os.path.join(workdir, "ramdisk")
        dtb = os.path.join(workdir, "dtb")

        with open(args.stock, "rb") as f:
            header = f.read(2048)
        kernel_addr, ramdisk_addr = struct.unpack_from("<II", header, 12)[0], struct.unpack_from("<I", header, 20)[0]
        tags_addr, page_size, header_version, os_version = struct.unpack_from("<IIII", header, 32)
        cmdline = header[64:576].split(b"\0")[0].decode()
        extra_cmdline = header[608:1632].split(b"\0")[0].decode()

        raw = open(args.stock, "rb").read()
        dtb_addr = struct.unpack_from("<Q", raw, 1652)[0]

        # os_version packs a/b/c (7 bits each) plus patch year-2000 and month
        os_ver = "{}.{}.{}".format((os_version >> 25) & 0x7f,
                                  (os_version >> 18) & 0x7f,
                                  (os_version >> 11) & 0x7f)
        os_patch = "{}-{:02d}".format(2000 + ((os_version >> 4) & 0x7f),
                                      os_version & 0xf)

        tmp_img = os.path.join(workdir, "boot.img")
        cmd = [
            sys.executable,
            args.mkbootimg,
            "--header_version", str(header_version),
            "--os_version", os_ver,
            "--os_patch_level", os_patch,
            "--kernel", args.kernel,
            "--ramdisk", ramdisk,
            "--dtb", dtb,
            "--pagesize", hex(page_size),
            "--base", "0",
            "--kernel_offset", hex(kernel_addr),
            "--ramdisk_offset", hex(ramdisk_addr),
            "--second_offset", "0",
            "--tags_offset", hex(tags_addr),
            "--dtb_offset", hex(dtb_addr),
            "--board", "",
            "--cmdline", cmdline + extra_cmdline,
            "--output", tmp_img,
        ]
        subprocess.run(cmd, check=True)

        avbtool = [sys.executable, args.avbtool]
        info = subprocess.run(avbtool + ["info_image", "--image", args.stock],
                              capture_output=True, text=True, check=True).stdout
        salt, in_boot = "", False
        for line in info.splitlines():
            if "Descriptor" in line or "Partition Name" in line:
                in_boot = "boot" in line if "Partition Name" in line else in_boot
            if "Salt:" in line and in_boot:
                salt = line.split("Salt:")[1].strip()
        if not salt:
            raise SystemExit("could not find boot salt in stock image")
        print("boot salt:", salt)

        shutil.copy(tmp_img, args.output)
        subprocess.run(avbtool + [
            "add_hash_footer",
            "--image", args.output,
            "--partition_size", str(len(raw)),
            "--partition_name", "boot",
            "--hash_algorithm", "sha256",
            "--salt", salt,
        ], check=True)
        print("wrote", args.output, os.path.getsize(args.output))
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


if __name__ == "__main__":
    main()
