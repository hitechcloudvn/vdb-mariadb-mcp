<p align="center"><img src="images/banner-vi.png" alt="Máy chủ MCP chỉ đọc cho vDB MariaDB"></p>

# Showcase: Máy chủ MCP chỉ đọc cho vDB MariaDB

[English](SHOWCASE.md) · **Tiếng Việt** · [Về README](../../README.vi.md)

Tám công cụ chẩn đoán để AI agent xem được vDB MariaDB mà không thể thay đổi dữ liệu.

Tải về: [PowerPoint](vdb-mariadb-mcp-vi.pptx) · [PDF](vdb-mariadb-mcp-vi.pdf)

## Cho agent xem, không cho agent sửa

| Trước đây | Với dự án này |
| --- | --- |
| Agent có toàn quyền chạy SQL trên production | Tám công cụ cố định, phiên chỉ đọc, có giới hạn thời gian và số dòng |
| Tin rằng TLS đã bật nhưng không ai kiểm tra | check_connection báo rõ có xác minh chứng chỉ và tên máy chủ hay không |
| Tìm truy vấn chậm mất cả giờ của người có kinh nghiệm | top_queries và explain_query chỉ ra câu lệnh và chỗ quét toàn bảng |

## Agent hỏi được những gì

<img src="images/features-vi.png" alt="Kiểm tra kết nối; Kiểm tra quyền; Truy vấn tốn nhất; EXPLAIN một câu SELECT; Gợi ý index; Vector và replication">

## Từ câu hỏi đến câu trả lời

<img src="images/flow-vi.png" alt="Agent gọi công cụ → Lấy thông tin đăng nhập → Mở phiên → Kiểm câu SQL → Trả kết quả">

## Bên trong máy chủ

| Thành phần | Nhiệm vụ |
| --- | --- |
| server.py | Máy chủ MCP và phần đăng ký công cụ |
| tools.py | Tám công cụ |
| sqlguard.py | Từ chối mọi thứ ngoài một câu SELECT thường |
| db.py, config.py | Phiên chỉ đọc, chế độ TLS, biến môi trường và keyring |
| plans.py, versions.py | Gói vDB, id tuỳ chọn, tính năng phiên bản, không có giá |
| tests/ | Unit test, test giao thức MCP và integration test |

## Kết nối với Claude Code

1. Tạo tài khoản database chỉ đọc cho agent
2. Lưu mật khẩu vào keyring bằng set-password
3. Khai báo máy chủ trong agent rồi gọi check_connection

```bash
BASE=https://github.com/hitechcloudvn/vdb-mariadb-mcp
REL=$BASE/releases/download/v0.1.0
WHEEL=$REL/vdb_mariadb_mcp-0.1.0-py3-none-any.whl
uvx --from "$WHEEL" vdb-mariadb-mcp set-password \
  --user <agent-user> --db-host <your-vdb-host>

claude mcp add vdb-mariadb \
  --env VDB_MARIADB_HOST=<your-vdb-host> \
  --env VDB_MARIADB_USER=<agent-user> \
  --env VDB_MARIADB_DATABASE=<app> \
  -- uvx --from "$WHEEL" vdb-mariadb-mcp
```

## Giới hạn cần biết

- **Ranh giới thật là tài khoản.** Luôn dùng tài khoản riêng quyền tối thiểu, không dùng user admin
- **Chế độ HTTP không có đăng nhập.** Chỉ để ở localhost hoặc sau reverse proxy có xác thực
- **Một số công cụ cần thêm quyền.** top_queries cần performance_schema, thông tin replica cần SLAVE MONITOR

## Xem trước bài giới thiệu

[<img src="images/deck-vi.png" alt="Xem trước bài giới thiệu">](vdb-mariadb-mcp-vi.pdf)
