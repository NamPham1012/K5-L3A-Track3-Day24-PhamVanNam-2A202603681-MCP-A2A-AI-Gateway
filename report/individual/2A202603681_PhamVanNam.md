# Báo cáo Day 24 · Track 3 · Phạm Văn Nam · 2A202603681

Fork: https://github.com/NamPham1012/K5-L3A-Track3-Day24-PhamVanNam-2A202603681-MCP-A2A-AI-Gateway

## 0. Dự đoán (trước thí nghiệm)

Commit dự đoán: `c51c33dcfafa021e5ae3157ec905d83eba10d6a9`.

| Điều kiện | Dự đoán retries | Dự đoán fallback_cases | Vì sao |
|---|---:|---:|---|
| fault=0 | 0 | 0 | Không tiêm lỗi nên không cần retry hay fallback do gateway. |
| fault=0.05 | khoảng 20 | khoảng 0 | Vài trăm request, đa số lỗi tạm được retry khắc phục. |
| fault=0.2 | khoảng 90 | khoảng 3 | Nhiều lần gọi bị lỗi hơn và một số có thể lỗi đủ ba lần thử. |

Kết quả đo: tại fault=0.05 có 16 retry và 0 fallback; tại fault=0.2 có 99 retry và
4 fallback, cao hơn dự đoán khoảng 9 retry và 1 fallback. Fault được tiêm ngẫu nhiên
trên mỗi lần gọi; ba lỗi liên tiếp cùng một request làm cạn số lần thử.

## 1. Thí nghiệm độ bền

Số từ `results/runs.csv`; cả ba lần dùng `workflow_sha=376af0a6128f`.

| note | workflow_sha | requests | server_calls | retries | failures | fallback_cases |
|---|---|---:|---:|---:|---:|---:|
| fault=0 | 376af0a6128f | 361 | 361 | 0 | 0 | 0 |
| fault=0.05 | 376af0a6128f | 361 | 377 | 16 | 0 | 0 |
| fault=0.2 | 376af0a6128f | 356 | 455 | 99 | 4 | 4 |

Ở fault=0.05, 16 retry giúp hoàn thành toàn bộ 100 case không có gateway fallback; ở
fault=0.2, 99 retry vẫn để 4 case bị lỗi tạm quá giới hạn. Server_calls lớn hơn
requests lần lượt 16 và 99 vì mỗi retry là thêm một lần gọi server; ở fault=0 cả hai
đều là 361. Bốn fallback tại fault=0.2 là L3A_MOCK_025, 032, 034, 039: các case được
hạ về insufficient_evidence và manual review, không suy đoán tiền hoàn.
Requests ở fault=0.2 giảm còn 356 do một số case dừng sớm khi nguồn hết retry.
Một lần chạy ở mỗi mức không đủ ước lượng ổn định xác suất lỗi.

## 2. Naive so với resilient (`day24 simulate`)

| Kịch bản | Naive: trạng thái / calls | Resilient: trạng thái / calls / retry / dedup |
|---|---|---|
| happy_path | OK / 4 | OK / 4 / 0 / 0 |
| transient_timeout | CRASH / 2 | OK / 3 / 1 / 0 |
| server_503_twice | CRASH / 1 | OK / 4 / 2 / 0 |
| hung_call | OK / 2 | OK / 3 / 1 / 0 |
| full_outage | CRASH / 2 | FALLBACK / 4 / 2 / 0 |
| not_found | CRASH / 1 | FALLBACK / 1 / 0 / 0 |
| bad_response | CRASH / 2 | FALLBACK / 2 / 0 / 0 |
| duplicate_calls | OK / 5 | OK / 2 / 0 / 3 |
| llm_primary_down | CRASH / 1 | OK / 1 / 0 / 0, provider phụ |
| llm_bad_json | CRASH / 1 | OK / 1 / 0 / 0, provider phụ |
| llm_all_down | CRASH / 1 | FALLBACK / 1 / 0 / 0, rule fallback |

Trong kịch bản server_503_twice, naive dừng sau 1 call; resilient hoàn thành với
4 calls và 2 retry nhờ backoff trong resilience. Mô phỏng LLM chỉ kiểm gateway có sẵn;
solver bài nộp không gọi LLM.

## 3. Phân tích 3 case

Các ref sau lấy từ output và trace của lần `final`, server không tiêm lỗi.

### 3.1 L3A_MOCK_007: insufficient_evidence

Khách nói đã trả tiền nhưng chưa biết tình trạng đơn. Order-agent gọi get_order và
consume `ev_MOCK_tX2lksvRQEW0j4fBTq4-j56S-MtkQDab`, kết quả found=false;
verifier trả insufficient_evidence, confidence 0.2, hoàn 0 BRL và yêu cầu kiểm tra thủ công.
Không có chứng cứ thanh toán nên không thể suy ra khách khai sai hay tạo tiền hoàn.

### 3.2 L3A_MOCK_021: xung đột ngày giao

Khách nói giao trễ 22 ngày. Order-agent dùng get_order
(`ev_MOCK_u4Z8DH13CJY0_0HCv8AOIwVe99uPL25C`) và get_order_items
(`ev_MOCK_MUT4Sgw9Uy_oO_gvpavW8fMswo-wn5qe`); shipment-agent dùng get_shipment
(`ev_MOCK_v6eQELuegC28zQofMCaEaAJlplbuZ2zW`). Policy-agent dùng late_delivery
(`ev_MOCK_okv4ks7codLjwg1vBteGDV_IXz3reiSU`) và data_sources
(`ev_MOCK_jvU8FdO03zQK2MrYReeAB9E-t7fcU3Ap`).
Hai nguồn bất đồng delivered_at, policy chọn shipment; kết luận late_delivery_logistics,
confidence 0.9, hoàn phí vận chuyển 14.10 BRL, trách nhiệm carrier_loggi.

### 3.3 L3A_MOCK_025: chưa chắc

Khách báo giao trễ 13 ngày. Lần final, order-agent dùng get_order
(`ev_MOCK_3Lhf64NJKV8l2Rcu5iMywtfqNavHqa0o`) và get_order_items
(`ev_MOCK__K7SoC2IGmUdkmMl8CHesRmrQB-HtDQI`), shipment-agent dùng get_shipment
(`ev_MOCK_nI8wnWr10vEoD9KnXFSr3CiqDrIn0dNF`), policy-agent dùng get_policy
(`ev_MOCK_McgNC-IoBVVm0TLrrFBu-wJyhVsGYjuL`); kết luận late_delivery_logistics,
confidence 0.9, hoàn 16.13 BRL. Tại fault=0.2, get_order hết ba lần thử nên cùng case
phải manual review; lần final không lỗi mới có đủ bằng chứng. Mức confidence 0.9 là
quy ước của solver, chưa được hiệu chỉnh bằng scorer hoặc đánh giá của con người.

## 4. Giới hạn

Bài là mô phỏng; các kết quả sau không nên suy rộng thành hiệu quả vận hành thực tế.

- Dữ liệu Olist có tình huống được bổ sung: các sự cố hoàn và trừ tiền không chứng minh
  tần suất thật ngoài sàn.
- Khiếu nại sinh theo mẫu: bộ phân loại từ khóa có thể không hiểu lời nói tự nhiên khác mẫu.
- Gateway local và lỗi tiêm ngẫu nhiên: thời gian và retry không phản ánh tải mạng thực.
- Scorer so với đáp án: điểm số không thay thế đánh giá của nhân viên chăm sóc khách hàng.

## 5. Ghi nhận hỗ trợ

Đã dùng Codex trong Orca để khảo sát, xây workflow, kiểm thử và soạn tài liệu; tham khảo README,
docs/GUIDE, docs/mock-server, docs/resilience, schema và rubric trong repo.
