# 青禾共绘课堂投影服务

任课老师从投影的固定视图选种子和颜料，助教按正式单向现场投影填色。教师端停联期间，助教可继续描边和投递已经领取的单据。收课后可复领终场画面、按颜料计数及每次实涂的出处。

## 运行

需要 Python 3.11 标准库。在项目根目录打开两个终端。

```sh
python3 -B -m board.projector_http --db projector.sqlite --port 8761
python3 -B -m lesson.teacher_http --db teacher.sqlite --port 8762 --projector-port 8761
```

两个入口均只监听 `127.0.0.1`，面向同机可信课堂操作者。启动时以一行 JSON 报出实际端口，`--port 0` 可请求系统分配端口。两份库必须使用不同路径。重复初始化保留数据，演示数据通过业务接口显式录入。领单响应中的 `order` 是供现场原样投递的单据。

## 调用顺序

所有路由使用 `POST` 和 JSON 对象。下表中的 `class_id` 是班号，`request_id` 在班内标识一次教师批准，`operation_id` 在班内标识一次描边，`finish_id` 标识一份结课记录。标识和颜料使用非空字符串。坐标为零起始的 `[行,列]`，墙用两个相邻格表示。

| 服务与路由 | 请求字段 | 响应 |
| --- | --- | --- |
| 教师或投影 `/open` | `class_id`, `rows`, `cols`, `palette` | 规格、颜料表和 `phase`。同参重开保留原状态 |
| 投影 `/contour` | `class_id`, `operation_id`, `edge`, `action` | `walls` 和 `sequence`。动作是 `add` 或 `remove`。同号同参复投不重作，返回当前围栏 |
| 教师 `/view` | `class_id` | 保存并返回校样可引用的 `view_id`、规格、围栏和取景序 |
| 教师 `/preview` | `class_id`, `view_id`, `seed`, `pigment` | `preview_id`、原选择及按行列排序的 `cells` |
| 教师 `/preview/get` | `class_id`, `preview_id` | 原校样 |
| 教师 `/issue` | `class_id`, `preview_id`, `request_id` | `order_id`、`pickup_id` 及原批准身份 |
| 教师 `/pickup` | `class_id`, `order_id` | `pickup_id` 和原 `order` |
| 投影 `/apply` | `class_id`, `order` | `applied`、原实涂格、颜料、现场序及 `first_receipt`，或者 `reproof` |
| 教师 `/receipt` | `class_id`, `request_id` | `unverified` 或附实际 `receipt` 的 `verified` |
| 投影 `/first-receipt` | `class_id`, `order_id` | 持久的实际首执 |
| 投影 `/view` 或 `/canvas` | `class_id` | 同一读截面的规格、围栏和序。`/canvas` 另含已涂格列表 `colors` |
| 投影 `/finish` 或 `/review` | `class_id`, `finish_id` | 冻结现场序、终场 `colors`、`coverage` 和按序排列的 `fills` |

开课时 `rows` 和 `cols` 须为正整数，`palette` 为顺序固定、非空且不重复的颜料列表。白板上未涂格从 `colors` 省略，逻辑值为空。可达格由四邻共享边决定，允许从未封闭的边绕行。校样固定当时看到的格集，后来同格数换区也需重校。首次投递返回重校后，如果围栏后来恢复，可同参再投。已经实涂的单据始终复领原结果。已结课的班可查看原画面和复领原成功单。同参开课保持 `closed`。

无效输入为 400，查无相符记录为 404。原号冲突、串班、班已关闭及范围不同为 409。重校用 `status: reproof` 表示，其余错误用 `error` 表示。教师端在取景或开课时遇到投影不可达返回 503。按单查实涂时尚无可核实的首执则返回 `unverified`，已核实结果可从教师库复领。

## 回归与演示

```sh
python3 -B check_project.py
python3 -B -m tests.support examples/class-day.json
```

标准核验入口由项目运行环境提供。回归使用隔离的临时目录、真实环回请求和 SQLite，包含提交后扣包、投影进程重开及结课的两种提交先后。演示读取样例中的 2×3 班级，在隔墙左边的两格先涂蓝再涂红。终场红色两格、蓝色零格，两次实涂各有原首执。另一个空班保存零格和空出处。
