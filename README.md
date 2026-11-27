# Aplikasi Daftar Tugas

Aplikasi web untuk mengelola tugas dalam tim dengan tiga tingkat pengguna. Dibuat dengan Python (Flask) dan MySQL.

## Fitur

- **Superadmin**: membuat dan menghapus akun, mengganti manager seorang staff, dan menghapus tugas yang diberikan manager.
- **Manager**: memberi tugas ke staff bawahannya, memindahkan tugas antar bawahannya, dan menghapus tugas yang ia berikan.
- **Staff**: menyelesaikan tugas dari manager dan membuat tugas harian untuk dirinya sendiri.
- Tugas punya judul, deskripsi, deadline, prioritas, status, dan riwayat (dibuat, dipindahkan, selesai).
- Dashboard berisi ringkasan, grafik penyelesaian 7 hari terakhir, tugas per prioritas, deadline terdekat, dan peringkat staff.
- Password disimpan sebagai hash, setiap form dilindungi token CSRF, dan hak akses dicek di sisi server.

## Teknologi

Python 3, Flask, Flask-SQLAlchemy, Flask-Login, Flask-WTF, PyMySQL, MySQL, Jinja2.
