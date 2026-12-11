
import json
import math
import os
from datetime import datetime

# KONFIGURASI VIRTUAL DISK
BLOCK_SIZE = 64          # 1 blok = 64 byte
TOTAL_BLOCKS = 1024      # Total kapasitas = 64 KB
DATA_FILE = "vfs_data.json"


def waktu_sekarang():
    return datetime.now().isoformat(timespec="seconds")


def buat_direktori():
    return {
        "type": "dir",
        "created_at": waktu_sekarang(),
        "children": {}
    }


def buat_file():
    return {
        "type": "file",
        "created_at": waktu_sekarang(),
        "content": "",
        "block_ids": []
    }


class VirtualFileSystem:
    def __init__(self):
        self.root = buat_direktori()
        self.current_path = []
        self.load()
        self.rebuild_allocations()

    def load(self):
        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)

                if (isinstance(data, dict)
                        and data.get("root", {}).get("type") == "dir"
                        and isinstance(data.get("root", {}).get("children"), dict)):
                    self.root = data["root"]
                    print("Data VFS berhasil dimuat.")
                else:
                    print("Format data tidak valid. Memulai VFS baru.")

            except (OSError, json.JSONDecodeError):
                print("Data gagal dibaca. Memulai VFS baru.")

    def save(self):
        temp_file = DATA_FILE + ".tmp"

        with open(temp_file, "w", encoding="utf-8") as f:
            json.dump(
                {"root": self.root},
                f,
                indent=4,
                ensure_ascii=False
            )

        os.replace(temp_file, DATA_FILE)

    def get_dir(self, path=None):
        if path is None:
            path = self.current_path

        node = self.root

        for name in path:
            if name not in node["children"]:
                return None
            node = node["children"][name]

        return node

    def path_text(self):
        return "/" + "/".join(self.current_path)

    def input_nama(self, pesan="Nama"):
        name = input(pesan + ": ").strip()

        if not name or name in (".", "..") or "/" in name or "\\" in name:
            print("Nama tidak valid.")
            return None

        return name

    def list_dir(self):
        directory = self.get_dir()

        print(f"\nIsi direktori: {self.path_text()}")

        if not directory["children"]:
            print("(Direktori kosong)")
            return

        for name, item in sorted(directory["children"].items()):
            if item["type"] == "dir":
                print(f"[DIR]  {name}/")
            else:
                size = len(item["content"].encode("utf-8"))
                blocks = self.file_blocks(item)
                print(f"[FILE] {name} | {size} byte | {blocks} blok")

    def mkdir(self):
        name = self.input_nama("Nama direktori")
        if name is None:
            return

        directory = self.get_dir()

        if name in directory["children"]:
            print("Nama sudah digunakan.")
            return

        directory["children"][name] = buat_direktori()
        self.save()
        print("Direktori berhasil dibuat.")

    def create_file(self):
        name = self.input_nama("Nama file")
        if name is None:
            return

        directory = self.get_dir()

        if name in directory["children"]:
            print("Nama sudah digunakan.")
            return

        directory["children"][name] = buat_file()
        self.save()
        print("File berhasil dibuat.")

    def file_blocks(self, file_node):
        return len(file_node.get("block_ids", []))


    def all_files(self, node=None):
        if node is None:
            node = self.root

        files = []

        for item in node["children"].values():
            if item["type"] == "file":
                files.append(item)
            elif item["type"] == "dir":
                files.extend(self.all_files(item))

        return files

    
    def find_free_blocks(self, jumlah, exclude_file=None):
            """
            Mencari blok kosong menggunakan algoritma First Fit.
            """
            if jumlah <= 0:
                return []

            occupied = set()

            for file_node in self.all_files():
                if file_node is exclude_file:
                    continue

                occupied.update(file_node.get("block_ids", []))

            free_blocks = []

            for nomor in range(TOTAL_BLOCKS):
                if nomor not in occupied:
                    free_blocks.append(nomor)

                    if len(free_blocks) == jumlah:
                        return free_blocks

            return None

    def rebuild_allocations(self):
        """
        Mempertahankan alokasi blok yang valid dan memberikan
        alokasi First Fit kepada file yang belum memiliki blok.
        """
        occupied = set()

        # Periksa dan pertahankan blok yang masih valid.
        for file_node in self.all_files():
            required = math.ceil(
                len(file_node["content"].encode("utf-8")) / BLOCK_SIZE
            )

            valid_ids = []

            for nomor in file_node.get("block_ids", []):
                if (
                    isinstance(nomor, int)
                    and 0 <= nomor < TOTAL_BLOCKS
                    and nomor not in occupied
                    and len(valid_ids) < required
                ):
                    valid_ids.append(nomor)
                    occupied.add(nomor)

            file_node["block_ids"] = valid_ids

        # Alokasikan blok yang masih kurang menggunakan First Fit.
        for file_node in self.all_files():
            required = math.ceil(
                len(file_node["content"].encode("utf-8")) / BLOCK_SIZE
            )

            missing = required - len(file_node["block_ids"])

            if missing > 0:
                free = self.find_free_blocks(missing)

                if free is None:
                    raise ValueError(
                        "Kapasitas virtual disk tidak mencukupi."
                    )

                file_node["block_ids"].extend(free)

        self.save()

        
    def set_file_content(self, file_node, content):
        ukuran = len(content.encode("utf-8"))
        required = math.ceil(ukuran / BLOCK_SIZE)

        current_blocks = file_node.get("block_ids", [])

        # Jika ukuran file mengecil, blok berlebih dilepaskan.
        if required <= len(current_blocks):
            file_node["content"] = content
            file_node["block_ids"] = current_blocks[:required]
            self.save()
            return True

        # Cari blok kosong tanpa menggunakan blok milik file lain.
        tambahan = required - len(current_blocks)
        free = self.find_free_blocks(tambahan, exclude_file=file_node)

        if free is None:
            return False

        # Pastikan blok lama tidak digunakan dua kali.
        free = [
            nomor for nomor in free
            if nomor not in current_blocks
        ]

        if len(free) < tambahan:
            occupied = set()

            for other_file in self.all_files():
                if other_file is not file_node:
                    occupied.update(other_file.get("block_ids", []))

            available = [
                nomor for nomor in range(TOTAL_BLOCKS)
                if nomor not in occupied
                and nomor not in current_blocks
            ]

            if len(available) < tambahan:
                return False

            free = available[:tambahan]

        file_node["content"] = content
        file_node["block_ids"] = current_blocks + free[:tambahan]

        self.save()
        return True

    
    def defragment(self):
        """
        Merapikan alokasi blok file mulai dari blok 0.
        Isi file tidak diubah.
        """
        files = self.all_files()

        total_required = sum(
            math.ceil(
                len(file_node["content"].encode("utf-8")) / BLOCK_SIZE
            )
            for file_node in files
        )

        if total_required > TOTAL_BLOCKS:
            raise ValueError("Kapasitas virtual disk tidak mencukupi.")

        next_block = 0
        moved_blocks = 0

        for file_node in files:
            old_blocks = file_node.get("block_ids", [])

            required = math.ceil(
                len(file_node["content"].encode("utf-8")) / BLOCK_SIZE
            )

            new_blocks = list(
                range(next_block, next_block + required)
            )

            for i in range(required):
                if i >= len(old_blocks) or old_blocks[i] != new_blocks[i]:
                    moved_blocks += 1

            file_node["block_ids"] = new_blocks
            next_block += required

        self.save()
        return moved_blocks


    def used_blocks(self):
        return sum(
        len(file_node.get("block_ids", []))
        for file_node in self.all_files()
    )

    def find_file(self, name):
        directory = self.get_dir()
        item = directory["children"].get(name)

        if item is None or item["type"] != "file":
            return None

        return item

    def write_file(self):
        name = input("Nama file: ").strip()
        file_node = self.find_file(name)

        if file_node is None:
            print("File tidak ditemukan di direktori ini.")
            return

        print("Masukkan isi baru file:")
        content = input("> ")

        if self.set_file_content(file_node, content):
            print("Isi file berhasil diperbarui.")
        else:
            print("Gagal: kapasitas virtual disk tidak mencukupi.")

    def read_file(self):
        name = input("Nama file: ").strip()
        file_node = self.find_file(name)

        if file_node is None:
            print("File tidak ditemukan di direktori ini.")
            return

        print(f"\n--- Isi {name} ---")
        print(file_node["content"])
        print("------------------")
        print("Dibuat:", file_node["created_at"])

    def delete_file(self):
        name = input("Nama file: ").strip()
        directory = self.get_dir()
        item = directory["children"].get(name)

        if item is None or item["type"] != "file":
            print("File tidak ditemukan.")
            return

        del directory["children"][name]
        self.save()
        print("File berhasil dihapus.")

    def change_dir(self):
        name = input("Nama direktori (.. untuk kembali): ").strip()

        if name == "..":
            if self.current_path:
                self.current_path.pop()
            else:
                print("Kamu sudah berada di root.")
            return

        directory = self.get_dir()
        item = directory["children"].get(name)

        if item is None or item["type"] != "dir":
            print("Direktori tidak ditemukan.")
            return

        self.current_path.append(name)

    def disk_status(self):
        used = self.used_blocks()
        free = TOTAL_BLOCKS - used

        print("\n=== STATUS VIRTUAL DISK ===")
        print(f"Ukuran blok   : {BLOCK_SIZE} byte")
        print(f"Total blok    : {TOTAL_BLOCKS}")
        print(f"Blok terpakai : {used}")
        print(f"Blok kosong   : {free}")
        print(f"Kapasitas     : {TOTAL_BLOCKS * BLOCK_SIZE} byte")
        print(f"Terpakai      : {used * BLOCK_SIZE} byte")
        print(f"Tersedia      : {free * BLOCK_SIZE} byte")

    def run(self):
        while True:
            print("\n========== VFS SIMULATOR ==========")
            print("Lokasi:", self.path_text())
            print("1. Lihat isi direktori")
            print("2. Buat direktori")
            print("3. Buat file")
            print("4. Tulis / ubah isi file")
            print("5. Baca file")
            print("6. Hapus file")
            print("7. Masuk direktori")
            print("8. Lihat status virtual disk")
            print("9. Simpan data")
            print("0. Keluar")
            print("===================================")

            pilihan = input("Pilih menu: ").strip()

            if pilihan == "1":
                self.list_dir()
            elif pilihan == "2":
                self.mkdir()
            elif pilihan == "3":
                self.create_file()
            elif pilihan == "4":
                self.write_file()
            elif pilihan == "5":
                self.read_file()
            elif pilihan == "6":
                self.delete_file()
            elif pilihan == "7":
                self.change_dir()
            elif pilihan == "8":
                self.disk_status()
            elif pilihan == "9":
                self.save()
                print("Data berhasil disimpan.")
            elif pilihan == "0":
                self.save()
                print("Data disimpan. VFS ditutup.")
                break
            else:
                print("Pilihan tidak valid.")


if __name__ == "__main__":
    vfs = VirtualFileSystem()
    vfs.run()