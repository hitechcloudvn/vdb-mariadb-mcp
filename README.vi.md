<p align="center"><img src="docs/presentation/images/banner-vi.png" alt="Máy chủ MCP chỉ đọc cho vDB MariaDB: Tám công cụ chẩn đoán để AI agent xem được vDB MariaDB mà không thể thay đổi dữ liệu"></p>

# Máy chủ MCP chỉ đọc cho vDB MariaDB

[English](README.md) · **Tiếng Việt**

Máy chủ MCP cho người muốn Claude Code, Codex, Cursor, VS Code hoặc OpenCode hỗ trợ làm việc với HiTechCloud vDB MariaDB. Agent có thể kiểm tra TLS và quyền, liệt kê truy vấn tốn nhất, giải thích một câu SELECT và gợi ý index, tất cả trong phiên chỉ đọc. Máy chủ xây trên [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) chính thức, dùng stdio hoặc streamable HTTP. Cần Python 3.11 trở lên.

> Dự án độc lập của HiTechCloud. Không phải sản phẩm chính thức của, và không được MariaDB Foundation hay MariaDB plc bảo trợ. MariaDB là nhãn hiệu của MariaDB plc / MariaDB Foundation.

**Showcase**: [tính năng, luồng xử lý, thành phần](docs/presentation/SHOWCASE.vi.md) · **Bài giới thiệu**: [PowerPoint](docs/presentation/vdb-mariadb-mcp-vi.pptx), [PDF](docs/presentation/vdb-mariadb-mcp-vi.pdf)

<p align="center"><img src="docs/presentation/images/features-vi.png" alt="Agent hỏi được những gì: Kiểm tra kết nối; Kiểm tra quyền; Truy vấn tốn nhất; EXPLAIN một câu SELECT; Gợi ý index; Vector và replication"></p>

## Cách hoạt động

<p align="center"><img src="docs/presentation/images/flow-vi.png" alt="Agent gọi công cụ → Lấy thông tin đăng nhập → Mở phiên → Kiểm câu SQL → Trả kết quả"></p>

## Công cụ

Mọi công cụ đều gắn `readOnlyHint: true`, `destructiveHint: false`.

| Công cụ | Trả về |
| --- | --- |
| `vdb_plans` | Các gói (Starter, Standard, Performance, Enterprise: vCPU, RAM, backup miễn phí), phiên bản 11.4 LTS (mặc định) / 11.8 LTS / 10.11 LTS và mọi tuỳ chọn đặt hàng kèm id trên form đặt hàng. **Không có giá**: dẫn tới [trang sản phẩm](https://hitechcloud.vn/vdb-mariadb/). Không cần cơ sở dữ liệu. |
| `check_connection` | Phiên bản máy chủ, dòng LTS của vDB (10.11 / 11.4 / 11.8), có hỗ trợ MariaDB Vector không, cipher/giao thức TLS, chứng chỉ **và** tên máy chủ đã được xác minh chưa, chế độ read-only, cảnh báo. |
| `check_account_privileges` | `SHOW GRANTS` của tài khoản agent, phân loại chỉ đọc / đọc-ghi / quản trị, role, `REQUIRE SSL`, `MAX_USER_CONNECTIONS`, `MAX_STATEMENT_TIME`, tài khoản dùng được công cụ nào. |
| `top_queries` | Digest câu lệnh từ `performance_schema` theo tổng thời gian, thời gian trung bình, số lần chạy, số dòng quét hoặc số lần không dùng index. |
| `explain_query` | `EXPLAIN FORMAT=JSON` (hoặc `ANALYZE FORMAT=JSON`) của **đúng một câu SELECT**, tóm tắt theo từng bảng và ghi chú (quét toàn bảng, filesort, bảng tạm, join buffer). Mọi câu khác đều bị từ chối. |
| `index_suggestions` | Bảng không có khoá chính, index thừa, khoá ngoại không có index; khi bật `performance_schema` thì thêm index không dùng tới và truy vấn không dùng index. Chỉ là gợi ý. |
| `vector_status` | Trên 11.8: cột `VECTOR`, `VECTOR INDEX`, cột chưa có index, tham số `mhnsw_*`. Trên 10.11/11.4: giải thích MariaDB Vector cần 11.8. |
| `replication_status` | `read_only`, vị trí GTID và, nếu có quyền `SLAVE MONITOR`, luồng replica, độ trễ, lỗi gần nhất. |

### Mô hình an toàn

* Mỗi phiên chạy `SET SESSION TRANSACTION READ ONLY` và `max_statement_time` (mặc định 15 giây);
  số dòng kết quả bị giới hạn (`VDB_MARIADB_MAX_ROWS`, mặc định 100).
* `explain_query` chỉ nhận đúng một `SELECT`/`WITH … SELECT`; từ chối nhiều câu lệnh, comment
  thực thi, `SELECT … INTO`, đọc có khoá và mọi DML/DDL. `ANALYZE` phải bật rõ ràng.
* Mật khẩu lấy từ biến môi trường hoặc keyring của hệ điều hành, không bao giờ xuất hiện trong
  kết quả công cụ, thông báo lỗi hay log.
* TLS mặc định `verify-full` (xác minh chuỗi chứng chỉ **và** tên máy chủ).
* Dù vậy, hãy cấp cho máy chủ này **một tài khoản riêng, quyền tối thiểu**. Ranh giới bảo mật là
  cơ sở dữ liệu, không phải chương trình này.

## Khi nào dùng công cụ này, khi nào dùng MariaDB AI Plugins chính thức

[MariaDB AI Plugins](https://github.com/mariadb/ai-plugins) chính thức (GPL-2.0) cung cấp máy chủ
MCP `mariadb-shell` và các skill MariaDB tổng quát. Dự án này không fork, đổi tên hay sao chép
chúng; hãy dùng cả hai:

| Nhu cầu | Dùng |
| --- | --- |
| Duyệt schema, chạy SQL tuỳ ý, hỏi đáp MariaDB tổng quát, CSDL phát triển | MCP `mariadb-shell` chính thức (`/plugin install dev@mariadb`) |
| Nên đặt gói/phiên bản/id tuỳ chọn vDB nào, không kèm giá | **vdb-mariadb-mcp** `vdb_plans` |
| Chứng minh kết nối tới vDB đã xác minh TLS và tài khoản agent có quyền tối thiểu | **vdb-mariadb-mcp** `check_connection`, `check_account_privileges` |
| Phân tích hiệu năng trên production mà không có đường ghi nào | **vdb-mariadb-mcp** `top_queries`, `explain_query`, `index_suggestions` |
| Sẵn sàng MariaDB Vector trên 11.8, sức khoẻ replication | **vdb-mariadb-mcp** `vector_status`, `replication_status` |

Cài cả hai bằng một lệnh cho Claude Code / Codex / Cursor / VS Code / OpenCode: xem
[hitechcloudvn/vdb-mariadb-agent-plugins](https://github.com/hitechcloudvn/vdb-mariadb-agent-plugins).
Tạo tài khoản quyền tối thiểu bằng
[hitechcloudvn/vdb-mariadb-agent-kit](https://github.com/hitechcloudvn/vdb-mariadb-agent-kit).

## Cài đặt

Python 3.11 trở lên. Cài từ GitHub release (không phát hành trên PyPI):

```sh
WHEEL=https://github.com/hitechcloudvn/vdb-mariadb-mcp/releases/download/v0.1.0/vdb_mariadb_mcp-0.1.0-py3-none-any.whl
uvx --from "$WHEEL" vdb-mariadb-mcp --version
# hoặc
pipx install "$WHEEL"
```

## Cấu hình

| Biến | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `VDB_MARIADB_HOST` | – | `<your-vdb-host>` lấy trong cổng khách hàng |
| `VDB_MARIADB_PORT` | `3306` | |
| `VDB_MARIADB_USER` | – | tài khoản riêng cho agent |
| `VDB_MARIADB_PASSWORD` | – | tuỳ chọn; nếu không có thì đọc từ keyring |
| `VDB_MARIADB_DATABASE` | – | schema mặc định |
| `VDB_MARIADB_SSL_MODE` | `verify-full` | `verify-full`, `verify-ca`, `require` (mã hoá, không xác minh), `disable` |
| `VDB_MARIADB_SSL_CA` | kho CA hệ thống | CA của chứng chỉ máy chủ |
| `VDB_MARIADB_STATEMENT_TIMEOUT` | `15` | giây, áp dụng qua `max_statement_time` |
| `VDB_MARIADB_MAX_ROWS` | `100` | số dòng tối đa mỗi công cụ (tối đa 1000) |

Lưu mật khẩu vào keyring của hệ điều hành thay vì file cấu hình:

```sh
vdb-mariadb-mcp set-password --user <agent-user> --db-host <your-vdb-host>
```

Một tài khoản phù hợp (hoặc dùng `vdb-agent-kit grants --role readonly --db <app>`):

```sql
CREATE USER 'vdb_agent'@'<your-ip>' IDENTIFIED BY '<strong-password>'
  REQUIRE SSL WITH MAX_USER_CONNECTIONS 5 MAX_STATEMENT_TIME 30;
GRANT SELECT, SHOW VIEW ON <app>.* TO 'vdb_agent'@'<your-ip>';
GRANT SELECT ON performance_schema.* TO 'vdb_agent'@'<your-ip>';   -- top_queries
GRANT SLAVE MONITOR ON *.* TO 'vdb_agent'@'<your-ip>';             -- replication_status
```

### Claude Code

```sh
claude mcp add vdb-mariadb \
  --env VDB_MARIADB_HOST=<your-vdb-host> --env VDB_MARIADB_USER=<agent-user> \
  --env VDB_MARIADB_DATABASE=<app> \
  -- uvx --from "$WHEEL" vdb-mariadb-mcp
```

### Cursor / VS Code (`mcp.json`)

```json
{
  "mcpServers": {
    "vdb-mariadb": {
      "command": "uvx",
      "args": ["--from", "https://github.com/hitechcloudvn/vdb-mariadb-mcp/releases/download/v0.1.0/vdb_mariadb_mcp-0.1.0-py3-none-any.whl", "vdb-mariadb-mcp"],
      "env": { "VDB_MARIADB_HOST": "<your-vdb-host>", "VDB_MARIADB_USER": "<agent-user>", "VDB_MARIADB_DATABASE": "<app>" }
    }
  }
}
```

(VS Code dùng khoá `servers` thay cho `mcpServers`.)

### Streamable HTTP

```sh
vdb-mariadb-mcp --transport http --host 127.0.0.1 --port 8000   # endpoint http://127.0.0.1:8000/mcp
```

Endpoint HTTP không tự xác thực: chỉ mở trên localhost hoặc đặt sau reverse proxy có xác thực.

## Phát triển

[![CI](https://github.com/hitechcloudvn/vdb-mariadb-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/hitechcloudvn/vdb-mariadb-mcp/actions/workflows/ci.yml)

```sh
pip install -e ".[dev]"
ruff check . && ruff format --check . && mypy
pytest                      # unit + kiểm thử giao thức MCP (in-process, stdio, HTTP)
pytest -m integration       # cần máy chủ MariaDB, xem tests/test_integration.py
```

CI chạy kiểm thử tích hợp trên MariaDB 10.11, 11.4 và 11.8, cả khi không TLS lẫn TLS `verify-full`
+ `performance_schema`, và cài wheel đã build để liệt kê công cụ qua stdio.

## Liên kết

* vDB MariaDB: https://hitechcloud.vn/vdb-mariadb/ · cổng khách hàng: https://my.hitechcloud.vn
* MariaDB AI Plugins chính thức: https://github.com/mariadb/ai-plugins
* Model Context Protocol: https://modelcontextprotocol.io

## Giấy phép

[Apache-2.0](LICENSE) © 2026 HiTechCloud. Dự án giao tiếp với MariaDB qua PyMySQL, không chứa mã
nguồn MariaDB Server hay connector.

## Tài liệu dự án

[Giấy phép](LICENSE) · [Thông báo pháp lý](NOTICE) · [Chính sách bảo mật](SECURITY.md) · [Đóng góp](CONTRIBUTING.md) · [Quy tắc ứng xử](CODE_OF_CONDUCT.md) · [Hỗ trợ](SUPPORT.md) · [Nhật ký thay đổi](CHANGELOG.md)
