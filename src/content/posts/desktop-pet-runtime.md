---
title: "一只桌宠的状态机：眨眼、表情、视线为什么不能各自为政"
published: 2026-12-05
description: "从三个真实故障出发，讲清透明桌宠运行时的三条边界：用仲裁器收敛状态、在 Wayland/Windows 上守住窗口层级、用 manifest v2 固化素材契约。附规则表、代码与排查清单。"
image: "/image/desktop_pet/2.png"
category: "桌面宠物开发"
draft: false
tags: [PyQt6, 状态机, 桌宠, 动画, Wayland, 架构设计, 测试]
---

# 一只桌宠的状态机：眨眼、表情、视线为什么不能各自为政

> **一句话结论：桌宠看起来"怪"，通常不是动画算法差，而是同一个状态有多个写入者。先把状态收敛到一个仲裁器，再守住窗口和素材两条边界。**

先看三个真实故障：

1. 眨眼眨到一半，AI 回复到了，眼睛突然睁大，表情贴片还盖在眼皮上。
2. 拖到屏幕中间松手，桌宠自己滑回底部；换到 Wayland 会话后，按住拖干脆没反应。
3. 开完一个视频会议回来，桌宠被压在三个普通窗口下面，只露出半只脚。

三件事分别属于**状态层、窗口层、素材层**，但根因是同一个：边界没定清楚，谁都能写、谁都能改、谁都能假设。

这篇不教你框眼睛，也不教你怎么填眨眼时间轴——那些在[系列第一篇使用指南](./desktop-pet-guide.md)里。本篇只回答一个问题：**当眨眼、表情、视线、气泡、物理位移同时存在时，运行时靠什么保证它们不互相踩。**

**读完你会得到：**

- 一张"来源 → 通道 → 优先级"的状态地图
- 仲裁器的六条硬规则，以及每条规则缺失后会出现什么故障
- 透明置顶窗口在 X11 / Wayland / Windows 上的差异与兜底
- manifest v2 为什么是契约而不是配置文件
- 一套能落地的测试分层与排查清单

---

## 目录

- [1. 先把问题说清楚：桌宠有五个通道](#channels)
- [2. 唯一状态源：一个不到 200 行的仲裁器](#arbiter)
- [3. 时间轴与半眼：把"什么时候闭"从渲染里拿出来](#timeline)
- [4. 窗口边界：透明置顶不是一行 flag](#window)
- [5. 素材边界：manifest 是契约，不是配置文件](#manifest)
- [6. 待机编排：组合，而不是加更多贴片](#director)
- [7. 怎么证明它不打架](#tests)
- [8. 运行时排查表](#trouble)
- [9. 结语：三条边界对应三幕故障](#end)

---

<a id="channels"></a>
## 1. 先把问题说清楚：桌宠有五个通道

把桌宠每一帧能被改变的东西列出来，其实只有五个：

| 通道 | 取值 | 谁想写 | 典型冲突 |
|---|---|---|---|
| `blink` | 半闭 / 全闭 | 眨眼时间轴、单击连眨 | 随机眨眼和 AI 眨眼撞车 |
| `expr` | normal / joy / sleepy / angry / sad / shy | 待机编排、AI 回复 | 眨眼到一半被表情顶掉 |
| `gaze` | 屏幕像素偏移 | 鼠标方向、待机"瞥一眼" | 两套视线同时算，来回跳 |
| `body` | 弹跳 / 摇摆 / 甩动 | 物理步进、单击反馈 | 拖动中还在自动漂移 |
| `bubble` | 一段文字 | 待机台词、AI 回复 | 随机台词顶掉聊天气泡 |

如果每个模块都直接改自己的状态，代码在单测里都能过，但合在一起就会出现开篇那三种现象——因为"最后写的那个赢"，而最后写的是谁，取决于线程调度和定时器顺序。

所以第一件事不是加功能，而是**规定谁有资格写、写到什么时候、被拒之后怎么办**：

```
timeline (3) ─┐
interaction(2) ┼─→ Arbiter.resolve() ─→ blink / expr / gaze / body / bubble
idle (1) ─────┘
```

所有来源都不直接改画面，只向仲裁器提交一次"占用"；渲染层每帧读一次最终结果。这样冲突从"运行时随机"变成了"规则可枚举"。

---

<a id="arbiter"></a>
## 2. 唯一状态源：一个不到 200 行的仲裁器

`arbiter.py` 刻意做得很小：纯 Python、零第三方依赖、时钟可注入。小不是目的，**可测**才是——所有优先级规则都能在不启动 Qt、不 sleep 的情况下验证。

核心常量只有两行：

```python
PRIORITY = {"timeline": 3, "interaction": 2, "idle": 1}
CHANNELS = ("blink", "expr", "gaze", "body", "bubble")
DEFAULT  = {"blink": None, "expr": "normal", "gaze": (0.0, 0.0),
            "body": None, "bubble": None}
```

提交占用的入口是 `request()`，它返回一个布尔值：**接受或拒绝，不排队、不延迟执行**。这一点很关键——如果被拒的请求排队等下一次机会，用户会看到"过一会儿突然眨一下"，比直接拒绝更像 bug。

```python
def request(self, source, channel, value, hold_ms=None, now_ms=None) -> bool:
    if source not in PRIORITY or channel not in CHANNELS:
        return False
    if channel in _TIMELINE_ONLY and source != "timeline":
        return False                      # blink 由时间轴独占
    now = self._now(now_ms)

    if source == "idle" and now - self._last_touch < self.guard_ms:
        return False                      # 刚被摸过，待机先安静

    if channel == "expr" and self._timeline_expr is not None \
            and source != "timeline":
        return False                      # 时间轴占用期间，表情只许它写

    h = self._hold[channel]
    if h is not None and h[2] > now:
        if PRIORITY[h[0]] >= PRIORITY[source]:
            return False                  # 低不打断高；同级不抢占
    ms = self.hold_ms if hold_ms is None else float(hold_ms)
    self._hold[channel] = (source, value, now + ms)
    return True
```

配套的六条规则，每一条都对应一类真实故障：

| 规则 | 实现 | 没有它会怎样 |
|---|---|---|
| 低优先级不打断高优先级 | 比较 `PRIORITY` | AI 表情被待机随机表情反复顶掉 |
| 同优先级不抢占 | `>=` 直接拒绝 | idle 在 calm / sleepy 之间自己抖 |
| 每次占用带 `until` | `tick()` 释放过期项 | 表情永远停在最后一次，不回 normal |
| `blink` 只允许时间轴写 | `_TIMELINE_ONLY` | 随机眨眼和 AI 眨眼同时改眼皮 |
| 时间轴期间 `expr` 强制覆盖 | `_timeline_expr` | 眨到一半被表情拉开，像"翻白眼" |
| 用户交互后有 guard | `touch()` + `guard_ms` | 刚摸完就被待机效果抢走 |

此外还有一条冷却：mood 切换默认 20 秒内不允许再次发生（`MOOD_COOLDOWN_MS`）。它防的不是单帧冲突，而是**低频抖动**——比如桌宠在"困"和"平静"之间每三秒换一次，看起来像卡住了。

每帧的出口只有一个：

```python
def resolve(self, now_ms=None) -> dict:
    now = self._now(now_ms)
    self.tick(now)
    out = {}
    for c in CHANNELS:
        h = self._hold[c]
        out[c] = h[1] if (h is not None and h[2] > now) else DEFAULT[c]
    if self._timeline_expr is not None:
        out["expr"] = self._timeline_expr   # 兜底强制覆盖
    return out
```

表情、视线、气泡的最终值只读 `resolve()`；眨眼相位由同一个 `timeline_phase()` 计算后交给合成层——因为 `blink` 通道本来就只允许时间轴写。写入一律走 `request()`，这条纪律比任何具体优先级都重要——**只要还有一处直接赋值，规则就可以被绕过，测试也挡不住。**

---

<a id="timeline"></a>
## 3. 时间轴与半眼：把"什么时候闭"从渲染里拿出来

眨眼时间轴最容易写成"在渲染循环里算一堆 if"。这个项目的做法是把相位计算抽成纯函数：

```python
u  = now_ms % cycle_ms
dt = (u - item.t) % cycle_ms          # 跨周期自动回绕
dt < hold / 2 且 item.half  → half
dt < hold                   → full
多组重叠                   → 取最近一次开始的那条
```

`timeline_phase()` 只做这一件事，输入时间、周期、条目，输出 `None / half / full`。好处有三个：

1. **可单测**：不用起窗口，直接喂 `now_ms` 就能断言边界。
2. **暂停即冻结**：相位基于动画时钟 `elapsed`，暂停时 `elapsed` 不再增长，时间轴自然停在原地，不会"暂停十分钟后一恢复就狂眨"。
3. **半眼是显式选项**：只有条目里写了 `half: true`，前半个 `hold` 才出现半闭；默认仍是原来的整段全闭，老素材观感不变。

真正贴回画面时，每个眼组只改自己的包围盒：

```python
for gi, ph in active.items():
    x0, y0, x1, y1 = group_rects[gi]
    frame = front[gi] if (ph == 0 and gi in front) else frames[0 if ph == 0 else -1]
    out[y0:y1, x0:x1] = frame[y0:y1, x0:x1]
```

这段看起来朴素，但它解决了多眼组最典型的 bug：组 1 闭眼时，组 2 的眼睛被"顺手"一起改掉。**分组不是 UI 概念，是渲染边界**——每个组有自己的 mask、包围盒和帧序列，互不越界。

需要强调的是：参数怎么配（组号、时刻、hold、循环周期）属于使用指南；这里只关心机制——**相位只有一个计算入口，渲染层不许自己写 `dt < hold/2`。**

---

<a id="window"></a>
## 4. 窗口边界：透明置顶不是一行 flag

创建一个桌宠窗口只需要几行：

```python
super().__init__(None,
    Qt.WindowType.FramelessWindowHint
    | Qt.WindowType.WindowStaysOnTopHint
    | Qt.WindowType.Tool)
self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
```

但"置顶"从来不是一劳永逸的。系统、合成器、其他应用都可能改变层级，所以运行时需要一条兜底链路。

### 4.1 置顶：每 1.2 秒自查一次

```python
self._top_guard = QTimer(self)
self._top_guard.setInterval(1200)
self._top_guard.timeout.connect(self._assert_topmost)
self._top_guard.start()
```

`_assert_topmost()` 做了三件克制的事：

- **只在真的被盖住时抬升**。Windows 上通过 `SetWindowPos(HWND_TOPMOST)` 判断并恢复，不抢焦点；其他平台用 `raise_()`。
- **弹窗期间主动让位**。右键菜单、下拉框、模态对话框存在时直接返回，否则桌宠会被抬到菜单上面，把用户正在点的东西挡住。
- **抬完把附属窗口再抬回来**。气泡、token 浮层、输入框属于桌宠的"子层级"，桌宠上移后它们不能被压在下面。

另外，`showEvent()` 里会立刻复核一次置顶，而不是等下一个 1.2 秒——打开设置再关闭时，桌宠不该在那一秒里被别的窗口盖住。

### 4.2 拖动：Wayland 不接受客户端自己 `move()`

这是平台差异最大的一块。Wayland 下普通客户端调用 `move()` 会被合成器直接忽略，表现为"按住拖完全没反应"。解法是越过 6px 拖动阈值后交给系统级移动：

```python
if self._wayland:
    if self._sys_moving:
        return
    wh = self.windowHandle()
    if wh is not None and wh.startSystemMove():
        self._sys_moving = True
        self.drag = None
        self.vel = [0.0, 0.0]      # 系统接管后不再叠自己的惯性
        return
self.move(gp - self.drag)
```

X11 仍走手动拖动，并保留松手惯性；关闭"落地回弹"时松手立即清零速度，避免残余惯性把窗口带偏。

### 4.3 视线：全局光标不是哪儿都有

视线跟随需要光标位置，但 Wayland 不向普通窗口暴露全局光标。运行时的处理是**只在一处归一化读数**：

```python
cur = (self._pointer if self._wayland and self._pointer is not None
       else QCursor.pos())
```

Wayland 下用窗口内最近一次鼠标事件位置，所以鼠标移出桌宠后会停在最后的方向——这是平台限制，不是 bug。X11 / Windows 则用全局光标，鼠标在屏幕任何位置都能跟随。

| 平台 | 拖动 | 置顶兜底 | 视线 |
|---|---|---|---|
| X11 | 手动移动 + 惯性 | `raise_()` | 全局光标 |
| Wayland | `startSystemMove()`，失败则无法移动 | `raise_()` | 窗口内最后位置 |
| Windows | 手动移动 + 惯性 | `SetWindowPos`（不抢焦点） | 全局光标 |

这三条边界合起来，才解释了开篇第二、三幕：拖动没反应不是动画问题，置顶丢失也不是"窗口写错了"，而是**每个平台都有自己的规则，运行时必须显式兜底**。

---

<a id="manifest"></a>
## 5. 素材边界：manifest 是契约，不是配置文件

素材和运行时之间只靠一个文件说话：`manifest.json`。v2 的结构不是"能存就行"，而是明确区分了**运行时需要什么**：

```json
{
  "schema_version": 2,
  "items": [{
    "stem": "xxx_pet",
    "width": 295, "height": 512,
    "anchor": {"x": 0.5, "y": 0.99},
    "display_height_px": 256,
    "parts": [
      {"id": "eye_l", "group": "g1", "eye_index": 0, "channel": "R",
       "mask": "xxx_pet_eye_l.png", "poly": [[...]]}
    ],
    "sway": [
      {"mask": "xxx_pet_hair1.png", "pivot": [88.0, 30.0], "tip": [131.0, 92.0]}
    ],
    "blink": {"enabled": true, "cycle": 8.0,
              "items": [{"group": 1, "t": 2.0, "hold": 0.2, "half": true}]}
  }]
}
```

几个字段值得单独说：

- **`parts[].id` 是稳定标识**，不随绘制顺序变化；`eye_index` 指回原始眼睛下标，过滤只改变"哪些索引参与"，不改变索引本身。
- **`group` 为 `null`** 表示装饰件，不参与眨眼、视线、表情；`g1/g2` 才是运行时分组。
- **`mask` 可以为 `null`**，但禁止复用上一个文件——迁移越界时要明确告警，而不是悄悄套用。
- **`anchor` 是脚底中心**，缩放时靠它保持"站在地面"；改裁切框后必须重新生成素材，手填眼睛坐标必然错位。
- **`sway` 的 `pivot` / `tip`** 分别定义固定端和静止发梢，长度和方向都从这两点算，不靠猜。

更重要的是工程约束：manifest 相关的核心文件是**保护文件**，相对基线必须零 diff，改动要单独授权并用 SHA256 校验。原因很直接——**它是素材生产端和运行时端唯一的共同语言**。schema 一改，所有已生成素材都可能失效；没有这层约束，"顺手改个字段"就会变成一批桌宠集体不眨眼。

所以这条边界的规则是：

1. 生产端只写契约里允许的字段；
2. 运行时缺字段时降级，而不是崩溃（例如表情覆盖层缺图时退回基态）；
3. 任何契约变更都要同时改生产端、运行时和测试，并留下迁移脚本。

---

<a id="director"></a>
## 6. 待机编排：组合，而不是加更多贴片

待机效果最直观的做法是"多加几个表情、多加几个动作"。但表情 × 视线 × 气泡的组合已经能产生上百种观感，再加贴片只会让状态爆炸。

`EffectDirector` 的定位是**建议者，不是写入者**：

```python
picked = self._pick(cfg)
if picked is None:
    return None
name, spec = picked
if name == self._last and len(self.effects) > 1:   # 同一效果不连播
    ...
return {"id": name, "expr": spec.get("expr", "normal"),
        "hold_ms": hold, "bubble": spec.get("bubble", "")}
```

它只返回"这次想做什么"，由 `PetWindow` 转成 `arbiter.request("idle", ...)`。三条约束保证它不会烦人：

- 用户刚交互完 3 秒内不主动打断；
- mood 切换带 20–40 秒冷却，不在 calm / sleepy 之间来回跳；
- 同一效果不连续播放，变化来自组合而不是频率。

还有一个容易被忽略的接线细节：**AI 对话进行中，待机的气泡请求要被屏蔽**。否则用户正在等回复，桌宠突然来一句随机台词，看起来就像"它没在听"。这条判断放在 `_update_state()` 里，而不是让 `EffectDirector` 知道聊天状态——编排层不该依赖业务层。

---

<a id="tests"></a>
## 7. 怎么证明它不打架

这类运行时 bug 的特点是"复现靠运气"，所以测试不能只靠手动点。项目把验证分成三层：

| 层级 | 做法 | 覆盖什么 |
|---|---|---|
| 纯逻辑 | 注入 `now_ms`，直接调 `Arbiter` | 优先级、过期释放、guard、半眼相位 |
| 源码守卫 | 读 `.py` 文本断言接线存在 | 防止"某个入口被删了但测试还是绿的" |
| GUI 冒烟 | `QT_QPA_PLATFORM=offscreen` | 窗口、气泡、嘴型、分组眨眼 |

`test_convergence.py` 基本就是本文第 2 节的规则表：

| 用例 | 断言 |
|---|---|
| `timeline_blocks_idle_expr_but_allows_gaze` | 时间轴占用 expr 时，idle 表情被拒，但视线仍可写 |
| `timeline_release_falls_back_then_idle_can_write` | 相位释放后回落默认值，idle 重新可写 |
| `same_priority_no_preempt` | 同级请求不抢占 |
| `higher_preempts_lower_and_lower_cannot_interrupt` | 高优先级可抢占，低优先级不可反向打断 |
| `blink_is_timeline_only` | 非时间轴来源写 blink 一律拒绝 |
| `hold_expiry_falls_back_to_default` | `until` 到期后回落默认 |
| `touch_guard_blocks_idle_and_mood` | 交互 guard 同时抑制 idle 与 mood |
| `blink_zero_gaze_off_by_default_and_opt_in` | 眨眼是否归零视线是显式选项 |
| `timeline_phase_half_opt_in_and_wraparound` | 半眼需显式开启，跨周期正确回绕 |

`test_state_extension_guard.py` 则守住"状态集合不能被偷偷扩张"：表情状态仍是 7 个；覆盖层键（`joy/sleepy/angry/sad/shy`）不能被当成状态；未知状态必须回退，`smile` 不能被别名成别的状态。

常用命令：

```bash
# 全量（需要 PyQt6）
QT_QPA_PLATFORM=offscreen python3 -m pytest -q

# Qt-free 干净环境（无 PyQt6）
MPLBACKEND=Agg python3 -m pytest -q -rs

# 保护文件相对基线零 diff
git diff --name-only v0.4.0 -- \
  desktop_pet/anim.py desktop_pet/arbiter.py desktop_pet/manifest_io.py \
  desktop_pet/manifest.schema.json desktop_pet/effect_table.json \
  desktop_pet/expr_state.py .github/workflows/tests.yml
```

当前工作树的回执是 `862 passed`（含 64 条 GUI 用例）；真干净 venv 下 `830 passed / 9 skipped / 0 failed`。skip 是 GUI 模块和既有 PyQt6 依赖用例，不是失败——**把 skip 记账清楚，和把失败修掉同样重要**，否则"绿"会变成自我安慰。

---

<a id="trouble"></a>
## 8. 运行时排查表

这一张只列本篇涉及的运行时问题；框眼睛、补点、白边那些在生产篇里。

| 你看到的现象 | 真正原因 | 先查哪里 |
|---|---|---|
| 眨眼眨到一半突然睁大 | 有模块绕过仲裁器直接写表情/眼皮 | 全局搜直接赋值，统一改走 `request()` |
| 表情闪一下又恢复 | `hold_ms` 太短，或 `until` 被提前释放 | 请求方的 hold 与 `resolve()` 时机 |
| 刚摸完就自顾自换表情 | 没有调用 `touch()`，或 guard 太小 | `mousePressEvent` 是否同时通知 director 与 arbiter |
| 所有来源都写不进去 | 时间轴相位没释放（`phase` 一直非 None） | 检查 `set_timeline_blink(None)` 是否执行 |
| Wayland 下按住拖不动 | 合成器忽略 `move()`，`startSystemMove()` 也失败 | 换 `QT_QPA_PLATFORM=xcb` |
| 松手后自己滑走 | 落地回弹开启且保留残余速度 | 右键关「落地回弹」，或慢拖慢放 |
| 置顶过一会儿丢失 | 系统/其他窗口改层级；弹窗期间主动让位是预期 | 1.2 秒自查是否在跑；弹窗结束后是否复核 |
| 鼠标移出桌宠后视线停住 | Wayland 不暴露全局光标 | 平台限制，不是 bug |
| 视线只有一只眼跟 | 自动检测的眼框被尺寸过滤 | 手工框整只眼窝 |
| 随机台词顶掉聊天气泡 | idle 气泡没有让位给 AI 对话 | `_update_state()` 里的 `_chat_busy()` 判断 |
| 缩放后脚离地 / 头被切 | `anchor` 不是脚底中心，或改了裁切未重生成 | 重新生成素材，别手改坐标 |
| 多只桌宠叠在一起 | 碰撞/层级由共享 PetPack 驱动 | 拖动中的窗口只推开别人，不主动挪 |
| 暂停恢复后眨眼节奏不对 | 相位基于动画时钟，暂停期间冻结 | 预期行为；恢复后从冻结处继续 |

排查顺序建议固定为：

```
状态冲突（谁在写） → 时间轴释放 → 交互 guard
        ↓
拖动/置顶（平台） → 素材契约（坐标/anchor）
```

先查状态，再查窗口，最后查素材——因为前两层的问题会伪装成"动画不对"，让人误以为要调参数。

---

<a id="end"></a>
## 9. 结语：三条边界对应三幕故障

回到开头：

- **眨眼被打断** → 状态边界：所有写入收敛到仲裁器，时间轴独占 blink；
- **拖不动 / 置顶丢失** → 窗口边界：平台差异显式兜底，弹窗期间主动让位；
- **素材对不上** → 素材边界：manifest 是契约，改动要授权、要迁移、要重生成。

这三条边界不产生新功能，但它们决定了功能能不能稳定地叠在一起。桌宠这种"小"应用反而最容易忽略这一点——因为每一块单独看都很简单，直到它们同时运行。

**上线前自检：**

```
① 还有没有绕过 arbiter 的直接状态写入？
② 时间轴相位在暂停/恢复/切素材时都能正确释放吗？
③ Wayland 和 X11 各拖一次，松手行为符合预期吗？
④ 弹窗、菜单、输入框打开时，置顶兜底会让位吗？
⑤ 改过裁切框的素材，重新生成并核对过 anchor 吗？
```

下一篇会讲第三条线：当运行时已经稳定，AI 对话、人设、长期记忆和多 Agent 会议怎么接进来，而不破坏这套状态边界。

> 先收敛状态，再谈效果。**规则清楚了，动画才有机会看起来"自然"。**
