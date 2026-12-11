
import math
from io import BytesIO
from datetime import datetime

from flask import (
    Flask,
    render_template,
    request,
    abort,
    redirect,
    url_for,
    send_file,
    flash
)

from werkzeug.utils import secure_filename

from main import (
    VirtualFileSystem,
    BLOCK_SIZE,
    TOTAL_BLOCKS,
    buat_direktori,
    buat_file
)
app = Flask(__name__)
app.secret_key = "vfs-simulator-local-key"

vfs = VirtualFileSystem()


def cari_direktori(path):
    """Mencari direktori berdasarkan path, misalnya /Dokumen."""
    node = vfs.root

    bagian_path = [
        bagian for bagian in path.strip("/").split("/")
        if bagian
    ]

    for nama in bagian_path:
        if nama not in node["children"]:
            abort(404)

        node = node["children"][nama]

        if node["type"] != "dir":
            abort(404)

    return node


def hitung_direktori(node):
    jumlah = 0

    for item in node["children"].values():
        if item["type"] == "dir":
            jumlah += 1 + hitung_direktori(item)

    return jumlah


def ambil_semua_file(node=None, path="/"):
    if node is None:
        node = vfs.root

    hasil = []

    for nama, item in sorted(node["children"].items()):
        lokasi = path.rstrip("/") + "/" + nama

        if item["type"] == "dir":
            hasil.extend(ambil_semua_file(item, lokasi))
        else:
            ukuran = len(item["content"].encode("utf-8"))

            hasil.append({
                "name": nama,
                "path": lokasi,
                "size": ukuran,
                "blocks": math.ceil(ukuran / BLOCK_SIZE)
            })

    return hasil


@app.route("/")
def dashboard():
    path = request.args.get("path", "/")

    if not path.startswith("/"):
        abort(400)

    direktori = cari_direktori(path)

    # Hanya tampilkan isi direktori yang sedang dibuka.
    items = []

    for nama, item in sorted(direktori["children"].items()):
        lokasi = path.rstrip("/") + "/" + nama

        if item["type"] == "dir":
            items.append({
                "name": nama,
                "type": "dir",
                "path": lokasi,
                "size": None
            })
        else:
            ukuran = len(item["content"].encode("utf-8"))

            items.append({
                "name": nama,
                "type": "file",
                "path": lokasi,
                "size": ukuran,
                "block_count": len(item.get("block_ids", [])),
                "block_ids": item.get("block_ids", [])
            })

    # Statistik dihitung dari seluruh sistem berkas.
    files = ambil_semua_file()
    used_blocks = vfs.used_blocks()
    free_blocks = TOTAL_BLOCKS - used_blocks

    disk = {
        "total": TOTAL_BLOCKS,
        "used": used_blocks,
        "free": free_blocks,
        "block_size": BLOCK_SIZE,
        "capacity": TOTAL_BLOCKS * BLOCK_SIZE,
        "used_bytes": used_blocks * BLOCK_SIZE,
        "free_bytes": free_blocks * BLOCK_SIZE,
        "usage": round(
            used_blocks / TOTAL_BLOCKS * 100, 1
        ),
        "file_count": len(files),
        "directories": hitung_direktori(vfs.root)
    }

        # VISUALISASI ALOKASI BLOK FIRST FIT
    blocks = [
        {"number": nomor, "status": "free", "owner": ""}
        for nomor in range(TOTAL_BLOCKS)
    ]

    for file in files:
        bagian = file["path"].strip("/").split("/")

        node = vfs.root
        for nama in bagian[:-1]:
            node = node["children"][nama]

        file_node = node["children"][bagian[-1]]

        for nomor in file_node.get("block_ids", []):
            blocks[nomor] = {
                "number": nomor,
                "status": "file",
                "owner": file["path"]
            }

    # Breadcrumbs (di luar loop file)
    breadcrumbs = []
    bagian_path = [p for p in path.strip("/").split("/") if p]
    path_sementara = ""

    for nama in bagian_path:
        path_sementara += "/" + nama
        breadcrumbs.append({"name": nama, "path": path_sementara})

    parent_path = (
        "/" + "/".join(bagian_path[:-1])
        if len(bagian_path) > 1
        else "/"
    )

    return render_template(
        "dashboard.html",
        disk=disk,
        blocks=blocks,
        items=items,
        path=path,
        breadcrumbs=breadcrumbs,
        parent_path=parent_path
    )


@app.route("/file", methods=["GET", "POST"])
def lihat_file():
    path = request.args.get("path", "")

    if not path.startswith("/") or path == "/":
        abort(400)

    bagian = [p for p in path.strip("/").split("/") if p]

    if not bagian:
        abort(404)

    nama_file = bagian[-1]
    path_direktori = bagian[:-1]

    direktori = cari_direktori(
        "/" + "/".join(path_direktori)
    )

    item = direktori["children"].get(nama_file)

    if item is None or item["type"] != "file":
        abort(404)

    pesan = None

    if request.method == "POST":
        content_baru = request.form.get("content", "")

        berhasil = vfs.set_file_content(item, content_baru)

        if not berhasil:
            pesan = "Gagal menyimpan: kapasitas virtual disk tidak mencukupi."

            return render_template(
                "file_view.html",
                name=nama_file,
                path=path,
                content=item["content"],
                pesan=pesan
            ), 400

        return redirect(url_for("lihat_file", path=path))

    return render_template(
        "file_view.html",
        name=nama_file,
        path=path,
        content=item["content"],
        pesan=pesan
    )

@app.route("/buat", methods=["POST"])
def buat_item():
    path = request.form.get("path", "/")
    nama = request.form.get("name", "").strip()
    jenis = request.form.get("type", "")

    # Validasi path
    if not path.startswith("/"):
        abort(400)

    direktori = cari_direktori(path)

    # Validasi nama
    if (
        not nama
        or nama in (".", "..")
        or "/" in nama
        or "\\" in nama
    ):
        flash("Nama file atau folder tidak valid.")
        return redirect(url_for("dashboard", path=path))

    # Periksa nama duplikat
    if nama in direktori["children"]:
        flash("Nama tersebut sudah digunakan.")
        return redirect(url_for("dashboard", path=path))

    # Membuat folder
    if jenis == "dir":
        direktori["children"][nama] = buat_direktori()
        flash("Folder berhasil dibuat.")

    # Membuat file
    elif jenis == "file":
        direktori["children"][nama] = buat_file()
        flash("File berhasil dibuat.")

    else:
        abort(400)

    # Simpan perubahan
    vfs.save()

    return redirect(url_for("dashboard", path=path))


@app.route("/hapus_file", methods=["POST"])
def hapus_file():
    path = request.form.get("path", "")

    if not path.startswith("/") or path == "/":
        abort(400)

    bagian = [p for p in path.strip("/").split("/") if p]

    if not bagian:
        abort(404)

    nama_file = bagian[-1]
    path_direktori = bagian[:-1]

    direktori = cari_direktori("/" + "/".join(path_direktori))
    item = direktori["children"].get(nama_file)

    if item is None or item["type"] != "file":
        abort(404)

    del direktori["children"][nama_file]

    vfs.save()

    return redirect(url_for(
        "dashboard",
        path="/" + "/".join(path_direktori)
    ))


@app.route("/hapus_direktori", methods=["POST"])
def hapus_direktori():
    path = request.form.get("path", "")

    if not path.startswith("/") or path == "/":
        abort(400)

    bagian = [p for p in path.strip("/").split("/") if p]

    if not bagian:
        abort(404)

    nama_direktori = bagian[-1]
    path_induk = bagian[:-1]

    direktori_induk = cari_direktori(
        "/" + "/".join(path_induk)
    )

    item = direktori_induk["children"].get(nama_direktori)

    if item is None or item["type"] != "dir":
        abort(404)

    # Menghapus direktori beserta seluruh isinya
    del direktori_induk["children"][nama_direktori]

    vfs.save()

    return redirect(url_for(
        "dashboard",
        path="/" + "/".join(path_induk)
    ))


@app.route("/upload", methods=["POST"])
def upload_file():
    path = request.form.get("path", "/")

    if not path.startswith("/"):
        abort(400)

    direktori = cari_direktori(path)

    uploaded_file = request.files.get("file")

    if uploaded_file is None or uploaded_file.filename == "":
        return redirect(url_for("dashboard", path=path))

    nama_file = secure_filename(uploaded_file.filename)

    if not nama_file:
        abort(400)

    # Cek apakah nama sudah digunakan
    if nama_file in direktori["children"]:
        return "Gagal: nama file sudah digunakan.", 409

    # Baca file dan pastikan formatnya UTF-8
    try:
        content = uploaded_file.read().decode("utf-8")
    except UnicodeDecodeError:
        return "Gagal: file harus menggunakan format teks UTF-8.", 400

    

    # Simpan file ke virtual file system
    file_baru = buat_file()

    direktori["children"][nama_file] = file_baru

    if not vfs.set_file_content(file_baru, content):
        del direktori["children"][nama_file]
        return "Gagal: kapasitas virtual disk tidak mencukupi.", 400

    return redirect(url_for("dashboard", path=path))


@app.route("/download")
def download_file():
    path = request.args.get("path", "")

    if not path.startswith("/") or path == "/":
        abort(400)

    bagian = [p for p in path.strip("/").split("/") if p]

    nama_file = bagian[-1]
    path_direktori = bagian[:-1]

    direktori = cari_direktori(
        "/" + "/".join(path_direktori)
    )

    item = direktori["children"].get(nama_file)

    if item is None or item["type"] != "file":
        abort(404)

    data = item["content"].encode("utf-8")

    return send_file(
        BytesIO(data),
        as_attachment=True,
        download_name=nama_file,
        mimetype="application/octet-stream"
    )


@app.route("/defragment", methods=["POST"])
def defragment():
    path = request.form.get("path", "/")

    try:
        moved_blocks = vfs.defragment()
        pesan = f"Defragmentasi berhasil. {moved_blocks} blok berhasil dirapikan."
    except ValueError as error:
        pesan = str(error)

    return redirect(url_for("dashboard", path=path))


if __name__ == "__main__":
    app.run(debug=True)