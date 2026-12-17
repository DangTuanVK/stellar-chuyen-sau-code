# code/mang -- chạy nút stellar-core trên một máy

Kịch bản dựng nút độc lập, mạng 4 trình xác thực và gửi giao dịch qua HTTP, dùng cho các
mục "Thực hành" của sách. Chạy bằng Python có `stellar-sdk` (sách dùng Python 3.12,
`stellar-sdk` 17.0.2) và stellar-core v30.0.0.

```bash
export STELLAR_CORE=/đường/dẫn/stellar-core     # mặc định: stellar-core trong PATH
python nut.py doclap /tmp/nut                   # nút độc lập, HTTP 11700, truy vấn 11701
python thanh_toan.py                            # root -> tài khoản "nhan-tien": 100 XLM
python nut.py info --http 11700
python nut.py dung /tmp/nut

python nut.py doclap /tmp/nut-tay --manual-close   # nút đóng sổ cái thủ công
python thanh_toan.py --dong-tay
python nut.py dongtay --so 10
python nut.py dung /tmp/nut-tay

python nut.py mang4 /tmp/mang4                  # A--D: HTTP 11710--11713, peer 11730--11733
python nut.py dung /tmp/mang4

THU_MUC=/tmp/mang-thu PY=python ./chay-mau.sh   # chạy lại mọi kết quả trong ket-qua/
```

| Lệnh | Việc |
|---|---|
| `doclap DIR` | Sinh `stellar-core.cfg` (`RUN_STANDALONE`), `new-db`, chạy nút nền (PID ghi ở `DIR/core.pid`), chờ cổng HTTP, hẹn nâng cấp lên giao thức 30 và chờ tới khi sổ cái báo phiên bản 30 |
| `dung DIR` | Dừng mọi nút có `core.pid` trong `DIR` bằng SIGTERM theo PID |
| `mang4 DIR` | Bốn trình xác thực A--D, quorum set `{t:3, [A,B,C,D]}` (`THRESHOLD_PERCENT=75`), nhật ký SCP mức TRACE; chờ cả bốn nút `Synced!`, đóng thêm 6 sổ cái, in hash sổ cái của từng nút và trích nhật ký SCP một slot của nút A |
| `dongtay` | Đóng sổ cái thủ công an toàn trên nút `--manual-close` (xem dưới) |
| `guitx BLOB` | Gửi giao dịch qua `/tx?blob=`, chờ tới khi số thứ tự của tài khoản nguồn tăng |

**Khóa.** Khóa nút sinh tất định: hạt giống Ed25519 = `sha256("stellar-chuyen-sau/nut-<tên>")`
(`<tên>` là `doc-lap`, `A`...`D`, `nhan-tien`). Tài khoản root của sổ cái khởi tạo có hạt
giống `sha256(passphrase mạng)`; với `"Standalone Network ; February 2017"` là
`GBZXN7PIRZGNMHGA7MUUUF4GWPY5AYPV6LY4UV2GL6VJGIQRXFDNMADI`. Đây là khóa thử công khai.

**Những điều đã gặp khi chạy thật** (chi tiết trong `ket-qua/`):

- Sổ cái khởi tạo có giao thức 0. Lời hẹn nâng cấp (`upgrades?mode=set`) hết hạn 15 phút
  sau `upgradetime`, so với `closeTime` của sổ cái (`Upgrades::removeUpgrades`). Nút độc lập
  dùng mốc 1970 được vì sổ cái kế tiếp đóng ngay; mạng 4 nút phải dùng mốc gần giờ hiện
  tại, nếu không các nút xóa lời hẹn ("Network upgrades cleared") và ở mãi giao thức 0.
- Nút xác thực không chạy độc lập cần kho lịch sử đọc được (ở đây là kho tệp `lich-su/`
  trong thư mục mỗi nút) và không được bật `HTTP_QUERY_PORT`. Vì vậy `guitx` (dùng
  `/getledgerentryraw` của cổng truy vấn) chỉ dùng với nút độc lập.
- stellar-core không lưu kết quả từng giao dịch vào cơ sở dữ liệu; luồng siêu dữ liệu
  (`METADATA_OUTPUT_STREAM`) không bật được trên nút xác thực. `guitx` chỉ xác nhận giao
  dịch đã vào sổ cái (số thứ tự tài khoản tăng); `thanh_toan.py` đọc thêm số dư đích.
- **`MANUAL_CLOSE`.** Ở chế độ độc lập + `MANUAL_CLOSE`, nút chạy đồng hồ ảo
  (`VIRTUAL_TIME`): khi rảnh, vòng lặp chính nhảy thẳng tới bộ hẹn giờ kế tiếp, nên đồng hồ
  ảo trôi khoảng 140--170 nghìn giây cho mỗi giây thật (264--343 nghìn với
  `FLOOD_DEMAND_PERIOD_MS=1000`). Bộ hẹn giờ đòi giao dịch
  (`TxDemandsManager`, `FLOOD_DEMAND_PERIOD_MS` mặc định 200 ms) để đồng hồ ảo dừng ở phần
  lẻ của giây; `manualclose` không kèm `closeTime` đặt đồng hồ về giây nguyên nhỏ hơn và
  nút dừng ở `releaseAssert(t >= mVirtualNow)` (`src/util/Timer.cpp:287`). Hai cách tránh,
  đều đã chạy 300 lần đóng liên tiếp không lần nào dừng:
  1. `FLOOD_DEMAND_PERIOD_MS=1000` (`nut.py doclap --manual-close` tự thêm); khi đó
     `manualclose` trơn dùng được (`nut.py dongtay --khong-closetime`).
  2. Luôn truyền `closeTime` tường minh (`nut.py dongtay`, mặc định): dò đồng hồ ảo bằng
     `closeTime=1` (bị từ chối, lời từ chối báo `now=`), sau đó gửi
     `closeTime = max(now, last+1) + 300`; nếu bị từ chối "too early" thì nhân đôi phần dư
     và thử lại.

  Vì `closeTime` theo đồng hồ ảo (cách 1: nhảy lên giờ thật rồi vượt xa), giao dịch không
  nên đặt `maxTime`: `thanh_toan.py` dùng `add_time_bounds(0, 0)`. Lưu ý `set_timeout(0)`
  của stellar-sdk đặt `maxTime` bằng giờ hiện tại, không phải "không hạn"; thử thật, giao
  dịch như vậy bị từ chối `txTOO_LATE`.

**Cổng.** Mặc định: nút độc lập HTTP 11700 (truy vấn 11701), peer 11720; mạng 4 nút
HTTP 11710--11713, peer 11730--11733. Đổi bằng `--http`, `--peer`.
