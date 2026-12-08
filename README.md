# Boom Online Background Click Manager

Ứng dụng Windows desktop (Python 3.12+ / PySide6 / PyWin32 / MSS / Pillow) hỗ trợ:
- Đăng nhập tài khoản trước khi vào menu chính.
- Tự động quét và chọn cửa sổ `BoomViet.exe` (hoạt động ở mọi kích thước cửa sổ, chế độ cửa sổ hoặc chạy nền).
- Thực thi chuỗi click theo tọa độ tương đối vùng Client Area (`PostMessage`), không di chuyển chuột thật và không cướp focus.
- Chế độ nâng cao (**Chỉnh tọa độ**): chụp ảnh cửa sổ bằng MSS + Pillow, đánh dấu/chỉnh sửa/đổi thứ tự điểm, lưu và tải JSON profile.

## Cài đặt

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Chạy ứng dụng

```powershell
.\.venv\Scripts\python.exe main.py
```

Mở trực tiếp chế độ Coordinate Editor nâng cao:

```powershell
.\.venv\Scripts\python.exe main.py --editor
```

## Kiểm thử

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

## Đóng gói file EXE

```powershell
powershell -ExecutionPolicy Bypass -File build_exe.ps1
```

File đầu ra: `dist\BoomClickManager.exe`.
