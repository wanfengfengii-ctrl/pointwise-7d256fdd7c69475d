# 开墙门单

沿用 README 中的两端 JSON `POST` 调用、班号、坐标、颜料和错误约定。出示时由助教原样转交教师端的响应。请在交付说明中注明全服务选用 `on_present`（投影收妥绑定）还是 `on_contour`（首拆附单绑定）。

| 调用 | 请求字段 | 成功响应 |
| --- | --- | --- |
| 教师 `/gate-order` | `class_id`、`request_id`、`view_id`、`edge`、`seed`、`pigment` | 完整原单。字段为上述六项以及 `gate_id`、`view_sequence`、`approved_cells` |
| 投影 `/gate-present` | `class_id`、`gate`（完整原单） | 当前门单结果 |
| 投影 `/gate-receipt` | `class_id`、`gate_id` | 当前门单结果 |
| 投影 `/contour` | 原描边字段。`remove` 可附已出示的 `gate_id` | 原围栏与现场序。门单终局通过 `/gate-receipt` 领取 |

原单的 `view_sequence` 是教师取景时的现场序。`approved_cells` 按行列排序，只列拆墙后新可达的格。墙的反序端点与原端点顺序等价。同班同请求号同参返原单，改参或另签一张返回 409。指定墙在取景中不存在或拆后没有新可达格时返回 400。

门单结果以 `status` 区分 `pending`、`applied` 和 `missed`，分别表示待拆、已实涂和已错过。两个终局都带 `gate` 原单、`operation_id` 实拆号和 `sequence` 实拆现场序。`applied` 还带排序后的 `cells`、`pigment` 与 `first_receipt`。`missed` 带 `reason`，首拆没有绑定为 `unbound`，已绑定而格集不符为 `region_changed`。尚未出示的门单若在第一次实拆之后才出示，终局指向那次实拆。已出示的门单在首拆后也可直接查终局。

查无对应门单号返回 404。串班、已受理编号异参、附单墙与所拆墙不一致返回 409。同一描边号改附另一张门单、补附或去掉门单，均属异参。复墙后可继续普通描边，旧门单终局仍按原号领取。投影结课以后，出示或查询只能复领已成的门单终局。班档 `fills` 中的示范实涂应与门单终局的 `first_receipt`、`cells` 和 `pigment` 一致。

## 课堂演练

`python3 -B -m examples.gate_day baseline` 在普通班先涂蓝左格。拆墙后投递原来批准右格的红单，得到 `reproof`。重新校样发红单会涂整行。结课可核对两次实际实涂。

功能交付后运行 `python3 -B -m examples.gate_day on_present` 或 `python3 -B -m examples.gate_day on_contour`，参数与公布口径一致。两格例用左格为种子，预先涂蓝左格，红门单批准右格。停教师端后出示，附门单拆墙。夹具转发实际请求并扣住响应。重开投影按原号得同一终局，蓝红各一格，归档含同一红色首执。

另一两格班在出示后用普通请求开墙。`on_present` 下右格变红，`on_contour` 下右格仍空。补墙再拆后原终局保持。三格班先批准开第一道墙新增第二、三格，随后在第二、三格之间加墙。附单拆第一道墙后只开墙，保留左格蓝色，门单记 `region_changed`。再移去余墙，终局仍指原实拆。

原运行清单 `.pointwise-runtime.json` 的核验和演示继续运行原课堂业务。上述命令使用独立临时数据库并通过环回 HTTP 办理，结果不符时以非零状态退出。
