# EXP-009 — mốc đề v4

**Trạng thái:** đề v4 lắp đủ, CHƯA ĐÓNG BĂNG. Các mục khác của sổ thí nghiệm (điều kiện
đo, kết quả, kết luận) do task sau viết.

## Rà nguồn thay thế

**Chuẩn đã dùng (chặt):** chỉ khai `source_any` khi file TỰ NÓ trả lời trọn câu hỏi, kể cả
tiền đề mà câu hỏi nêu (ví dụ "công cụ theo dõi thử nghiệm", "ứng dụng FastAPI"). Mắt xích
chỉ có qua đường dẫn URL hay qua kiến thức người đọc đã biết trước không tính.

**Vì sao:** câu một-nguồn chỉ nhận đúng file khai trong `source`. Nếu một file khác tự nó
trả lời trọn câu hỏi, hệ dẫn file đó vẫn đúng nhưng bị chấm "dẫn sai nguồn" oan. Trường
`source_any` (+ `quote_any` nguyên văn) mở rộng tập nguồn chấp nhận; từ Task 16 khai được cả
ở cấp lượt của chuỗi `multi_turn` (`H01.2`).

**Cách rà:** `CORPUS_PATH=$PWD/bench/corpus_v4 uv run --project services/chat-service python bench/audit_v4.py`
liệt kê **30 ứng viên** (24 câu + 6 lượt hội thoại): file khác chứa chuỗi chấm của câu (so
bằng `norm()` của runner). Chứa chuỗi chưa đủ — từng file được mở và đọc đoạn quanh chuỗi
khớp; chỉ khai khi file đó **tự nó trả lời trọn câu hỏi trong đúng ngữ cảnh câu hỏi**.
Không khai khi chuỗi khớp chỉ là trùng ngẫu nhiên (số trong một khối số liệu khác, từ phổ
thông, mã dùng lại mà không nói gì về điều câu hỏi hỏi).

**Kiểm cơ học sau khi khai:** chạy lại `audit_v4.py` (bỏ qua file đã khai) — còn 26 dòng
(112 cặp), khớp đúng tập "không khai" dưới đây; `run_bench.py --dry-run` xác nhận mọi `quote_any`
nguyên văn (gồm cả cấp lượt).

**Kết quả:** trong 121 cặp (câu, file) ứng viên, khai **9 cặp** trên **9 câu/lượt** (7 câu v3 + 2 lượt hội thoại); 112 cặp còn lại không khai. (Vòng sửa 1 gỡ M03, M06 → 19-versioning và H03.1 → 20-jobs; vòng sửa 2 gỡ H01.2 → 08-experiment-tracking, 09-tuning — xem bảng.)

### Bảng phán quyết

| Câu | File ứng viên | Phán | Lý do |
|---|---|---|---|
| S02 | 01-design/02-systems-design.md | **khai** | Nêu nguyên văn không gian nhãn đã giới hạn thành đúng bốn thẻ — cùng tập "danh mục đã phê duyệt". |
| S02 | 06-testing/18-testing.md | không | `value_set` của kỳ vọng dữ liệu ("expected labels") — tập kiểm hợp lệ, không phải danh sách được phê duyệt của sản phẩm. |
| S02 | 02-data/03-preparation.md, 02-data/04-exploratory-data-analysis.md, 03-model/07-training.md, 03-model/08-experiment-tracking.md, 03-model/09-tuning.md, 03-model/10-evaluation.md, 03-model/11-serving.md, 08-production/20-jobs-and-services.md | không | Tên thẻ chỉ xuất hiện trong số đếm dữ liệu, kết quả dự đoán hay số liệu theo lớp — không nói đó là danh mục được phê duyệt. |
| S03 | 03-model/09-tuning.md | **khai** | "dùng cùng `mlflow_callback` từ bài học theo dõi thử nghiệm … theo dõi tới MLflow" — tự trả lời công cụ theo dõi thử nghiệm là MLflow. |
| S03 | 03-model/11-serving.md, 04-developing/12-scripting.md, 08-production/20-jobs-and-services.md | không | MLflow chỉ xuất hiện trong mã (`set_tracking_uri`, thư mục `mlflow/` trên S3) — không nói đó là công cụ theo dõi thử nghiệm. |
| S03 | 07-reproducibility/19-versioning.md | không | File không tự nêu tiền đề của câu hỏi — nhắc "MLflow artifact và backend store" để nói chỗ lưu mô hình; vai "công cụ theo dõi thử nghiệm" chỉ có qua đường dẫn URL. |
| S05 | 03-model/07-training.md, 03-model/08-experiment-tracking.md, 03-model/09-tuning.md, 03-model/10-evaluation.md, 08-production/20-jobs-and-services.md, 08-production/21-cicd.md, 08-production/22-monitoring.md | không | "f1" chỉ là khoá trong khối số liệu hoặc một mục trong danh sách số liệu — không file nào nói f1 là metric được chọn để tối ưu. |
| S08 | 04-developing/13-cli.md | không | `--threshold default=0.9` là mặc định của CLI `serve.py` cho `ModelDeployment`, không phải ngưỡng mặc định của lớp `ModelDeploymentRobust` mà câu hỏi nêu tên. |
| S08 | 03-model/07-training.md, 03-model/08-experiment-tracking.md, 03-model/09-tuning.md, 03-model/10-evaluation.md, 08-production/20-jobs-and-services.md, 08-production/21-cicd.md, 08-production/22-monitoring.md | không | "0.9" trùng ngẫu nhiên (đầu số liệu 0.92…, `tune.uniform(0.3, 0.9)`, `typer==0.9.0`, phiên bản 0.9.1, `bind(threshold=0.9)` không phải mặc định). |
| S11 | 03-model/11-serving.md, 05-utilities/15-documentation.md, 08-production/23-data-engineering.md | không | "developer"/"nhà phát triển" trùng ngẫu nhiên (URL Nvidia, ngữ cảnh viết tài liệu, tài khoản dbt) — không nói người dùng mục tiêu. |
| S12 | 03-model/10-evaluation.md | không | "microservice" nói chung về hệ ML trong production, không trả lời mô hình cần được triển khai thế nào khi suy luận trực tuyến. |
| M03 | 07-reproducibility/19-versioning.md | không | File không tự nêu tiền đề của câu hỏi — có S3 cho artifact store của MLflow khi production, nhưng vai "công cụ theo dõi thử nghiệm" của MLflow chỉ có qua đường dẫn URL (mắt xích thứ nhất của câu `hops: 2`). |
| M03 | 08-production/20-jobs-and-services.md, 08-production/21-cicd.md | không | Chép sổ đăng ký mô hình lên S3 trong luồng triển khai — không gọi tên artifact store của công cụ theo dõi thử nghiệm. |
| M03 | 05-utilities/14-logging.md, 06-testing/18-testing.md, 08-production/23-data-engineering.md | không | S3 nhắc trong ngữ cảnh khác (lưu log, nguồn dữ liệu của Great Expectations, data lake). |
| M04 | 07-reproducibility/19-versioning.md | **khai** | "dịch vụ cơ sở dữ liệu (ví dụ: PostgreSQL RDS) làm kho lưu trữ phụ trợ" cho MLflow khi production. |
| M04 | 08-production/23-data-engineering.md | không | PostgreSQL chỉ là một lựa chọn cơ sở dữ liệu phổ biến, không gắn với MLflow. |
| M05 | 03-model/09-tuning.md | **khai** | `mlflow_callback = MLflowLoggerCallback(...)` cắm vào `RunConfig(callbacks=[mlflow_callback])` của Ray Tune, kèm câu giải thích mọi lần chạy được theo dõi tới MLflow. |
| M06 | 07-reproducibility/19-versioning.md | không | File không tự nêu tiền đề của câu hỏi — có cả hai vế local (`/tmp/mlflow`) và production (S3), nhưng MLflow là "công cụ theo dõi thử nghiệm được dùng trong khoá học" chỉ có qua đường dẫn URL. |
| M06 | 08-production/20-jobs-and-services.md | không | Chỉ có lệnh `aws s3 cp` sổ đăng ký lên S3 — thiếu vế local và không nói về artifact store. |
| M07 | 03-model/07-training.md | không | "OpenAI" là nhà cung cấp API LLM, không liên quan ai dùng Weights and Biases. |
| M08 | 02-data/05-preprocessing.md, 03-model/11-serving.md | không | "HuggingFace" là URL từ vựng / framework phục vụ, không liên quan ai dùng Comet ML. |
| M09 | 03-model/07-training.md, 03-model/08-experiment-tracking.md, 03-model/09-tuning.md, 04-developing/12-scripting.md, 05-utilities/16-styling.md, 06-testing/18-testing.md | không | "checkpoint" là cấu hình checkpoint khi huấn luyện, `.ipynb_checkpoints`, Checkpoints của Great Expectations — không nói lớp Predictor suy luận theo lô nạp mô hình từ đâu. |
| M10 | 04-developing/13-cli.md | không | Chỉ có `--threshold … threshold for \`other\` class` — thiếu vế "vì sao cần lớp `other`". |
| M10 | 03-model/07-training.md, 03-model/08-experiment-tracking.md, 03-model/09-tuning.md, 03-model/10-evaluation.md, 08-production/20-jobs-and-services.md, 08-production/23-data-engineering.md | không | "other" là tên thẻ trong dữ liệu/kết quả hoặc từ tiếng Anh thường; "0.9"/"threshold" trùng ngẫu nhiên. |
| M11 | 03-model/07-training.md, 03-model/10-evaluation.md, 06-testing/18-testing.md, 08-production/20-jobs-and-services.md, 08-production/21-cicd.md, 08-production/22-monitoring.md, 08-production/23-data-engineering.md | không | "giám sát"/"monitoring" xuất hiện ở ngữ cảnh khác (học có giám sát, bài giám sát, dashboard) — không so yêu cầu vận hành của suy luận trực tuyến với theo lô. |
| O03 | 01-design/02-systems-design.md, 02-data/03-preparation.md, 02-data/04-exploratory-data-analysis.md, 02-data/05-preprocessing.md, 02-data/06-distributed-data.md, 03-model/07-training.md, 03-model/08-experiment-tracking.md, 03-model/09-tuning.md, 03-model/10-evaluation.md, 03-model/11-serving.md, 06-testing/18-testing.md, 08-production/20-jobs-and-services.md, 08-production/22-monitoring.md, 08-production/23-data-engineering.md | không | "phân loại"/"tag"/"classification" trùng ở khắp nơi; không file nào ngoài 01-product-design phát biểu bài toán chính của khoá học. |
| O04 | 01-design/01-product-design.md, 01-design/02-systems-design.md, 02-data/05-preprocessing.md, 02-data/06-distributed-data.md, 03-model/08-experiment-tracking.md, 03-model/09-tuning.md, 03-model/11-serving.md, 05-utilities/15-documentation.md, 05-utilities/17-pre-commit.md, 08-production/21-cicd.md, 08-production/22-monitoring.md, 08-production/23-data-engineering.md | không | "integration"/"tích hợp"/"đơn vị" theo nghĩa thường (tích hợp sản phẩm, CI, thư viện tích hợp sẵn) — không liệt kê loại kiểm thử. |
| O06 | 03-model/07-training.md | không | Ca giáp ranh. Đây là thang baseline của bước huấn luyện (ngẫu nhiên → quy tắc → thêm độ phức tạp): bước đầu là mô hình ngẫu nhiên, và đây là lộ trình chọn mô hình chứ không phải nguyên tắc "thủ công trước ML" của thiết kế hệ thống. |
| O06 | 01-design/01-product-design.md, 03-model/10-evaluation.md, 04-developing/12-scripting.md, 05-utilities/17-pre-commit.md, 08-production/20-jobs-and-services.md, 08-production/21-cicd.md, 08-production/22-monitoring.md, 08-production/23-data-engineering.md | không | "thủ công"/"rule-based"/"manual" ở ngữ cảnh khác (phân loại thủ công, phân tích lỗi, `torch.manual_seed`, chạy hook thủ công, đo trôi bằng quy tắc). |
| P06 | 08-production/22-monitoring.md | không | "955" trùng ngẫu nhiên giữa chữ số của `'distance': 0.014705955982208252` — không phải `element_count` của bộ kỳ vọng. |
| F01 | 02-data/04-exploratory-data-analysis.md | **khai** | `all_tags.most_common()` → `('natural-language-processing', 310)` đứng đầu — tự trả lời trọn trên cùng tập dữ liệu. |
| F04 | 05-utilities/14-logging.md, 05-utilities/16-styling.md, 06-testing/18-testing.md | không | `config.py` chỉ được nhắc khi đặt `LOGS_DIR`, khi `# NOQA`, hay trong bảng coverage — không nói đó là nơi đặt thiết lập dùng chung. |
| F08 | 03-model/07-training.md | **khai** | `CustomPreprocessor._fit` dựng cả `class_to_index` và `index_to_class` (nghịch đảo) — tự đủ hai vế. |
| F08 | 03-model/10-evaluation.md, 06-testing/18-testing.md | không | Chỉ DÙNG hai từ điển (`preprocessor.index_to_class[...]` khi giải mã dự đoán, `len(preprocessor.class_to_index) == 4`, tham số `index_to_class` của `decode` trong test) — không nói từ điển nào đổi nhãn sang số và chiều ngược. |
| L06 | 04-developing/12-scripting.md | **khai** | Cùng `ScalingConfig(... _max_cpu_fraction_per_node=0.8)` trong script huấn luyện. |
| A02 | 06-testing/18-testing.md | không | File có đủ 9 tên tệp nhưng rải ở ba chỗ: bảng coverage (:283–289) liệt kê 7/9, còn `evaluate.py` và `serve.py` chỉ hiện ở câu "không kiểm tra" (:67) và danh sách `omit` (:310). Không câu nào liệt kê toàn bộ gói `madewithml` — muốn ra đáp án phải ráp bảng coverage với danh sách `omit`, nên file không tự trả lời trọn câu hỏi. |
| H01.1 | 02-data/06-distributed-data.md | không | Nói về `train_test_split` của Ray và bản sửa phân tầng — câu hỏi hỏi bước pandas (`sklearn`, đối số `stratify`). |
| H01.2 | 03-model/07-training.md | **khai** | Luồng Ray: `ds = load_data()` rồi `stratify_split(ds, stratify="tag", …)` — tự trả lời hàm chia trên Ray. |
| H01.2 | 03-model/08-experiment-tracking.md | không | File không tự nêu tiền đề của câu hỏi — `load_data` không được định nghĩa, nguồn của `ds` là Ray Dataset chỉ có ở 07-training. |
| H01.2 | 03-model/09-tuning.md | không | File không tự nêu tiền đề của câu hỏi — `load_data` không được định nghĩa, nguồn của `ds` là Ray Dataset chỉ có ở 07-training. |
| H03.1 | 08-production/20-jobs-and-services.md | không | File không tự nêu tiền đề của câu hỏi — `@serve.ingress(app)` chỉ nằm trong một mẹo về scale, file không có chữ FastAPI nào nên không nói `app` là ứng dụng FastAPI được gắn vào Ray Serve. |
| H03.2 | 08-production/21-cicd.md | **khai** | Workflow serve chạy `anyscale service rollout --service-config-file deploy/services/serve_model.yaml`, kèm "mô hình … được triển khai vào thực tiễn". |
| H05.1 | 08-production/21-cicd.md | không | Chỉ `pip install mkdocstrings==0.21.2` — không nói plugin đọc docstring để điền trang tài liệu. |
| H07.1 | 08-production/23-data-engineering.md | không | S3 là lựa chọn data lake, Snowflake là data warehouse — không nói về chỗ lưu tập dữ liệu thay GitHub khi lập phiên bản. |
| K07 | 01-design/02-systems-design.md | không | (Task 18a — sau khi K07 nhận "có trọng số") Trùng ngẫu nhiên: "có trọng số" trong định nghĩa f1 (:38), "micro" trong "microservices" (:107) — không nói kiểu trung bình của số liệu tổng thể hay lát cắt. |

**Bổ sung Task 18a (soát trước đóng băng):** đổi chuỗi chấm của K07 làm `audit_v4.py` thêm 1 cặp ứng viên (dòng K07 ở trên, không khai) — tổng thành 122 cặp, khai vẫn 9.
