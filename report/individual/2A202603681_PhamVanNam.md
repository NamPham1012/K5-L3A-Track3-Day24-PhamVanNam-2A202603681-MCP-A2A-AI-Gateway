# Báo cáo Day 24 · Track 3 · Phạm Văn Nam · 2A202603681

Fork: https://github.com/NamPham1012/K5-L3A-Track3-Day24-PhamVanNam-2A202603681-MCP-A2A-AI-Gateway

## 0. Dự đoán (trước thí nghiệm)

Commit dự đoán: sẽ ghi mã sau khi được chủ sở hữu duyệt commit.

| Điều kiện | Dự đoán retries | Dự đoán fallback_cases | Vì sao |
|---|---:|---:|---|
| fault=0 | 0 | 0 | Không tiêm lỗi nên không cần retry hay fallback do gateway. |
| fault=0.05 | khoảng 20 | khoảng 0 | Vài trăm request, đa số lỗi tạm được retry khắc phục. |
| fault=0.2 | khoảng 90 | khoảng 3 | Nhiều lần gọi bị lỗi hơn và một số có thể lỗi đủ ba lần thử. |

Đối chiếu dự đoán với số đo và giải thích cơ chế: sẽ cập nhật sau thí nghiệm.

## 1. Thí nghiệm độ bền

Chưa chạy ba điều kiện fault; bảng requests, server_calls, retries, failures và fallback_cases
sẽ lấy nguyên từ `results/runs.csv` sau khi commit dự đoán và chạy thực nghiệm.

## 2. Naive so với resilient

Sẽ ghi bảng và phân tích từ `day24 simulate` sau checkpoint.

## 3. Phân tích 3 case

Sẽ chọn từ output và trace thực tế sau lần chạy cuối: một case insufficient_evidence,
một case data_conflicts và một case sai hoặc chưa chắc; nêu ref, kết luận và confidence.

## 4. Giới hạn

- Dữ liệu Olist có tình huống được bổ sung: các sự cố hoàn và trừ tiền không chứng minh
  tần suất thật ngoài sàn.
- Khiếu nại sinh theo mẫu: bộ phân loại từ khóa có thể không hiểu lời nói tự nhiên khác mẫu.
- Gateway local và lỗi tiêm ngẫu nhiên: thời gian và retry không phản ánh tải mạng thực.
- Scorer so với đáp án: điểm số không thay thế đánh giá của nhân viên chăm sóc khách hàng.

## 5. Ghi nhận hỗ trợ

Đã dùng Codex trong Orca để khảo sát, xây workflow, kiểm thử và soạn tài liệu; tham khảo README,
docs/GUIDE, docs/mock-server, docs/resilience, schema và rubric trong repo.
