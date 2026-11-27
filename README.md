
# Aplikasi Daftar Tugas Muhammad Prama Maulana (Flask + MySQL)

aplikasi ini ditujukan untuk melengkapi tugas soal pemrograman dari Team HR CIMB Niaga.

## Cara Instalasi :

1. Buat database di MySQL:

   ```sql
   CREATE DATABASE todo_app CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   ```
2. Install dependensi (disarankan pakai virtualenv):

   ```bash
   python -m venv venv
   source venv/bin/activate        # Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. buat file`.env`
4. Salin `.env.example` jadi `.env`, lalu isi `DB_USER`, `DB_PASSWORD`, dan `SECRET_KEY`.
5. Buat tabel dan akun superadmin pertama:

   ```bash
   flask --app app init-db
   ```

   Login awal: `admin` / `admin123` (ubah lewat `ADMIN_USERNAME` / `ADMIN_PASSWORD` di `.env`,
   dan tetap ganti password setelah login pertama lewat menu "Ganti password").
6. Jalankan:

   ```bash
   flask --app app run
   ```

   Buka http://127.0.0.1:5000

## Hak akses :

| Aksi                                 | Superadmin | Manager                          | Staff                                     |
| ------------------------------------ | ---------- | -------------------------------- | ----------------------------------------- |
| Buat / hapus akun                    | ya         | -                                | -                                         |
| Ubah manager seorang staff           | ya         | -                                | -                                         |
| Beri tugas ke staff bawahan          | -          | ya                               | -                                         |
| Pindahkan tugas antar staff bawahan  | -          | ya (hanya tugas yang ia berikan) | -                                         |
| Hapus tugas dari manager             | ya (semua) | ya (hanya yang ia berikan)       | -                                         |
| Hapus tugas pribadi staff            | tidak      | tidak                            | -                                         |
| Selesaikan tugas                     | -          | -                                | ya (tugas dari manager dan tugas sendiri) |
| Buat tugas harian untuk diri sendiri | -          | -                                | ya                                        |

## Catatan :

- Satu staff punya satu manager. Menghapus manager membuat staff-nya "belum punya manager"
  sampai superadmin memilihkan manager baru di halaman Akun.
- Menghapus akun ikut menghapus tugas yang diberikan ke atau dibuat oleh akun itu.
- Tugas yang sudah selesai tidak bisa dipindahkan.
- Riwayat (dibuat, dipindahkan, selesai) bisa dilihat di halaman detail tugas.
