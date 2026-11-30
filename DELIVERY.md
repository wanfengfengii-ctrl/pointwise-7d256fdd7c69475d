# 开墙门单交付说明

## 统一口径

全服务统一选用 **`on_present`（投影收妥绑定）**。助教把原单出示给投影（`/gate-present`）
并被收妥时，门单即完成绑定；此后第一次实际拆墙——无论该次描边是否附 `gate_id`——都兑现
这张门单。`on_contour`（仅在拆墙附单时绑定、无附单的首拆先办）未采用。

## 口径含义

- 出示收妥后门单为 `pending`；无效果的描边和同号重投不算实拆。
- 取景后的第一次实际拆墙决定终局，复墙不恢复资格：
  - 已绑定且现场新可达格与原批准格完全一致：照常开墙并给新可达格上色，原可达格保色，
    终局 `applied`，实涂作为一条 fill 计入原结课档（`first_receipt`、`cells`、`pigment`
    与门单终局一致）。开墙与这次实涂在同一事务提交，画面不会先显示开墙再显示实涂。
  - 已绑定但格集不符：只开墙不上色，终局 `missed`，原因 `region_changed`。
  - 出示发生在第一次实拆之后：终局 `missed`，原因 `unbound`，指向那次实拆。
- 每班一张门单：同班同请求号同参返原单，改参或另签一张返回 409。
- 投影结课以后，出示或查询只能复领已成的门单终局；待拆门单和新出示均按班已关闭返回 409。

## 办理与核验

办理字段、路由和错误约定见 `GATE.md`，普通课堂业务见 `README.md`，两者行为不变。

```sh
python3 -B check_project.py                       # 回归（含 tests/test_gates.py）
python3 -B -m tests.support examples/class-day.json
python3 -B -m examples.gate_day baseline          # 普通班对照
python3 -B -m examples.gate_day on_present        # 门单演示，参数与公布口径一致
```
