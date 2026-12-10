# Architecture Record · Day 24 · Track 3

## 1. System overview

`day24 run` đọc từng input, coordinator định hướng theo lời khiếu nại, giao specialist lấy
evidence qua MCP, áp policy, rồi verifier kiểm trước khi trả output; CLI ghi output và trace.
Lời khách chỉ chọn hướng điều tra, không quyết định sự thật hoặc số tiền.

## 2. Agent ownership

| Actor | Input | Quyền và trách nhiệm | Handoff |
| --- | --- | --- | --- |
| Coordinator | case_id, lời khách, order IDs | Chọn nhánh và tổng hợp; không gọi tool trực tiếp | Giao tác vụ có case_id |
| Order | order ID | get_order, get_order_items; kiểm đơn và item | Evidence đơn và item |
| Payment | order ID | get_payments; kiểm capture | Evidence thanh toán |
| Shipment | order ID | get_shipment; kiểm giao hàng | Evidence tracking |
| Refund | order ID | get_refunds; kiểm trạng thái hoàn | Evidence hoàn |
| Policy | topic | get_policy; lấy luật theo nhánh và nguồn ưu tiên | Evidence policy |
| Verifier | output nháp, refs trong case | Không gọi tool; kiểm invariant | PASS hoặc hạ cấp |

## 3. Giao tiếp giữa các agent

Coordinator phát `task_assigned` với target và decision code; specialist nhận case_id cùng
tham số thuộc phạm vi, ghi `tool_result_consumed`, rồi `handoff` với ref và decision code.
Gateway giới hạn timeout, số lần retry; mỗi nhánh tuần tự, không có vòng giao việc lặp.
CLI ghi `case_received` và `case_finalized`; không ghi prompt, suy luận hay dữ liệu cá nhân.

## 4. Evidence lifecycle

MCP client kiểm envelope theo contract; gateway phân lập cache theo case, tool và tham số.
Mỗi evidence đã dùng được ghi trace, tổng hợp ref duy nhất trong output cùng case;
`found=false` là evidence vắng mặt, không được biến thành dữ kiện có thật.
Không tạo, đổi hoặc dùng ref từ case khác.

## 5. Failure policy

Gateway hiện có xử lý timeout, 503/5xx và 429 bằng retry tối đa ba lần thử cùng backoff,
jitter và timeout mỗi lần; lỗi dai dẳng được CLI hạ xuống insufficient_evidence.
Lỗi request và response không hợp lệ không được biến thành dữ kiện; dữ liệu thiếu hoặc
không đọc được ở solver tạo insufficient_evidence, confidence 0,2 và zero refund.
Với delivery date xung đột, policy `data_sources` xác định tracking của shipment là nguồn
ưu tiên, đồng thời ghi cả hai nguồn trong `data_conflicts`; thiếu policy thì hạ cấp.
Không dùng LLM. Retry và cache được giới hạn trong gateway hiện có.

## 6. Verification invariants

Chỉ dùng order ID từ case; ref trong output lấy từ các kết quả đã consume trong cùng case.
Kiểm tiền không âm, tổng refund lines khớp tổng BRL, no_action không hoàn, action_required
có hành động, confidence trong [0,1] và có evidence; khi không thỏa, hạ cấp an toàn.
Entity ID được lấy từ evidence, không suy đoán seller hay payment; schema được CLI kiểm
trước khi ghi. Thiếu chứng cứ dẫn đến manual review thay vì kết luận chắc chắn.

## 7. Reproducibility

Python 3.12, môi trường `.venv` và `pip install -e ".[dev]"`; không dùng model hay seed ở
solver, các case được CLI chạy tuần tự. Tải Olist và release theo README, kiểm hash world;
chạy `day24 mock-server`, `day24 mcp-tools`, `day24 run --note dev`,
`day24 validate`, `pytest -q` và `python -m student_agent.workflow_check` để kiểm các biên.
Thí nghiệm fault chỉ chạy sau commit dự đoán, với mỗi
điều kiện khởi động lại server; sau đó chạy final không lỗi, package và verify.
Gateway là mô phỏng local, policy và dữ liệu bổ sung không đại diện hệ thống thật.
