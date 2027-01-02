# 博客动态场景交接文档

供后续接手的 AI 和开发者使用。本文描述当前本地实现，记录调试入口与用户已经明确的视觉偏好。优化前先阅读相关代码，实际行为以代码为准。

## 1. 项目与当前状态

- 项目目录为 `/home/wxx/sk/fuwari-blog`。这是基于 Fuwari 的 Astro 静态博客，使用 TypeScript、Svelte、CSS、Tailwind 和 pnpm。
- 线上地址为 [sk233333.github.io](https://sk233333.github.io/)，仓库为 [sk233333/sk233333.github.io](https://github.com/sk233333/sk233333.github.io)。本次改动在本地，未执行提交或部署。
- 当前工作区已有大量未提交、未跟踪的场景代码及图片。先查看 `git status --short`，保留已有改动和源图。
- 主图是用户提供的二次元雨景。用户多次要求人物、挂布、窗扇等分层运动，建筑和人物主体保持稳定，避免整图扭曲。最新要求是恢复整幅主图左右飘动，现已用平移实现自动漂移和鼠标联动。
- 最近一次 `astro check`、`tsc --noEmit`、`astro build`、`pagefind --site dist` 和 `git diff --check` 已通过。类型检查有一条原有未使用变量提示。已在 headless Chrome 中完成主页天气/时间组合、副图、移动端、减少动态效果、Swup 切换以及资源失败降级的自动化截图与状态核对；仍建议在真实设备上人工确认动态观感与性能。

## 2. 功能与页面

| 页面 | 当前效果 | 主要入口 |
| --- | --- | --- |
| 主页 `/` | 二次元主图整体左右平移、鼠标水平视差；发丝、上下挂布、两扇窗户独立动画；眨眼、雨雪、伞面水珠、涟漪、薄雾和光照 | `src/components/BlogHero.astro`、`src/scripts/rain-scene.ts`、`src/styles/rain-scene.css` |
| 文章 `/posts/…` | 雾色人物副图，发丝、衣物、围巾和芦草分层摆动，白色细点缓慢漂落，薄雾移动 | `src/components/ArticleScene.astro`、`src/styles/article-scene.css` |
| 关于 `/about/` | 秋日副图，两侧人物头发、衣摆、飘带独立摆动，叶片局部摆动及前景飘落 | `src/components/AutumnScene.astro`、`src/styles/autumn-scene.css` |
| 归档 `/archive/` | 雪景副图，人物马尾、侧发、衣袖独立摆动，远中近雪花和低处薄雾 | `src/components/WinterScene.astro`、`src/styles/winter-scene.css` |

`src/layouts/MainGridLayout.astro` 将场景放入共享横幅。路由相关的 `is-home`、`is-post`、`is-autumn-page`、`is-winter-page` 类由 `src/layouts/Layout.astro` 在首屏渲染和 Swup 页面切换时维护。场景 CSS 控制对应页面的显示与横幅高度。导航、设置入口和站点视觉样式分别见 `src/components/Navbar.astro`、`src/components/widget/DisplaySettings.svelte`、`src/styles/site-polish.css`。

## 3. 主页实现细节

### 图层与运动

主图使用 1920 × 997 的源图，保存在 `src/assets/images/rain-scene/source.jpg`。所有图层以源图像素坐标定位，再转换成百分比，保证裁切和缩放时对齐。

1. `daylight.webp` 是完整静态图，加载期间和降级时显示。
2. `scene-plate.webp` 是移除可动部分后的底板。窗扇、挂布和发丝的原区域经过修补，避免移动时显露原来的轮廓。
3. `window-left.webp`、`window-right.webp` 是窗扇透明图层。CSS 在各自铰链附近设置变换原点，通过透视旋转响应鼠标，另有小幅自主摆动。格栅之间的背景尽量留在底板。
4. `cloth-main.webp`、`cloth-upper.webp` 是上下挂布的 8 帧图集。挂布边缘固定，内部波动。
5. `hair-back.webp`、`hair-middle.webp`、`hair-front.webp` 是发丝的 16 帧图集。前后发层幅度不同，使用 Canvas 插值播放。眼睛闭合由 `blink.webp` 局部覆盖，单次眨眼间隔随机约 6.5～13 秒，闭合快、睁开略慢并带轻微眼睑位移。
6. 伞面水珠、屋面涟漪、窗户暖光为独立层（水珠与暖光为 CSS 元素，涟漪为 CSS 圆环元素）。水珠先停留并轻微放大，再沿伞骨滑落；窗口暖光拆成四个按窗格裁切的小块，普通透明叠加，两处呼吸错开相位，透明度低于临界值时整层隐藏。远近雨滴、雪花、云层、薄雾与日光使用独立 CSS 层，按天气显示。雨滴分近中远三层（宽度、速度、透明度和 z-index 不同，不再使用逐滴模糊滤镜）；雪花分三层并使用三条不同摆动轨迹。切换天气时雨雪、涟漪和水珠淡入淡出，非活动粒子暂停动画。
7. `.rain-stage` 包含底板、窗扇、挂布、发丝和场景内 SVG。它用 CSS `scene-float` 左右平移，并通过 `--window-look-x` 叠加鼠标偏移。标题、导航和视口天气层不随主图平移。平移不改变各图层形状。鼠标位置由 `rain-scene.ts` 做 rAF 阻尼插值后写入 `--window-look-x/y`（时间常数约 95ms），同时驱动舞台平移和窗扇旋转，CSS 不再使用 transition 重启。
8. 风吹动挂布和发丝的速度由 `rain-scene.ts` 的阵风调度器驱动：随机间隔约 4～9 秒出现一次持续 1.5～3.1 秒的阵风，快起慢落，再经低通平滑；不同天气有各自的风速与阵风倍率。风值只驱动 Canvas 的动画时钟，不再每几百毫秒写入 CSS 变量，避免雨滴层整体重算样式。窗扇的自主摆动作用在独立的 `rotate` 属性上，保持在合成器内。
9. 光照调色拆成两部分：静态图片层（底板、窗扇、眨眼）以及水珠/涟漪元素由 CSS `filter: brightness() saturate()` 负责；发丝与挂布画布在 `rain-scene.ts` 绘制时用 `ctx.filter` 施加同样的亮度/饱和度，并随 850ms 光照过渡逐帧插值。稳定光照下每层只保留 2 帧 LRU 预调色缓存，重绘直接合成缓存帧，不再逐帧经过 `ctx.filter`；仅在 850ms 过渡期间临时直绘过滤，过渡结束缓存自动回填，缓存帧与直绘过滤结果逐像素一致。不要把滤镜加回 `.rain-art` 或画布元素，否则每帧重绘都会重算整幅滤镜。调色叠加层（`scene-grade`、`scene-light`、薄雾）都改成普通透明混合，不再对整屏使用 `mix-blend-mode`；太阳光色向白偏移 50% 以接近原来的 screen 观感。`site-polish` 与导航去掉了 `backdrop-filter`。

当前主图宽度至少为容器的 110%，给平移留边。漂移范围在 `src/styles/rain-scene.css` 的 `--stage-float-range`、`--stage-pointer-range` 和 `scene-float` 中调整。移动端使用 `--stage-anchor` 和 `left: clamp(...)` 保留人物并避免露底。增大幅度时应同步检查两端是否露出背景。

### 动画与加载

`src/scripts/rain-scene.ts` 读取图集并在底板与全部图层就绪后添加 `scene-layers-ready`。加载失败时会继续显示完整静态图。Canvas 动画挂布与发丝均按约 30 FPS 播放，使用阵风调度器驱动的风速时钟。离开视野或页面隐藏时停止 Canvas 绘制，CSS 动画通过 `scene-offscreen` 暂停。鼠标位置写入 `--window-look-x/y`，离开场景、滚动、失焦或页面隐藏后阻尼回中。

降级分为两层：底板是必需项，底板失败时保持完整静态图；单张发丝、挂布图集或窗扇失败不会拖垮整个分层，失败图层用完整主图对应坐标的静态裁剪填充（画布绘制或窗扇替换为画布），其余图层继续动画。每个画布和窗扇各自带 `is-ready` 类，分别就绪后显示。

排查时查看图片请求、Canvas 图集尺寸、`scene-layers-ready`、`scene-offscreen` 和各图层 `is-ready` 类。系统启用 `prefers-reduced-motion: reduce` 时，运动会关闭或显示静态画面（主图保留分层但停在首帧，副图显示原图）。

### 天气与时间设置

- 设置入口位于导航栏的“显示设置”，组件为 `src/components/widget/SceneSettings.svelte`，由 `DisplaySettings.svelte` 引入。
- 时间有自动、白天、傍晚、晚上；天气有天晴、阴天、小雨、大雨、下雪。作者默认使用自动光照和小雨。
- `src/scripts/scene-preferences.ts` 使用 localStorage 键 `blog-home-scene-v3` 保存选择，并发送 `blog-scene-preferences-change` 事件。跨标签页通过 storage 事件同步。
- `rain-scene.ts` 根据浏览器本地时间插值光照参数，自动模式每分钟更新。天气影响亮度、饱和度、色温、云雾、雨雪和部分风速。设置仅影响当前浏览器。
- 夜晚有独立的 `--nightness`（0~1，随 `lights` 表插值并随 850ms 过渡）控制：夜晚亮度/饱和度提高且天气压暗减弱（避免乘出 0.45 的死黑），`shadeStrength` 与 `--weather-veil` 减弱、夜晚 `windows` 设为 0 关闭两侧窗格暖光，暖光只来自中央灯笼层 `.scene-lantern-light`（位于 `.rain-stage` 内，按原图灯笼中心 (1132,198) 附近定位在 `left:58.55%;top:21.4%`，三层普通径向渐变：暖白纸芯→橙黄晕→下方暖反光，透明度随 `--nightness` 变化），`.scene-mist` 白天浅雾按 `--mist-base * (1 - nightness * 0.75)` 变淡，避免浅蓝白雾把夜景暗部抬成奶灰色。调夜晚观感优先改这里，不要再加全屏深色遮罩或 blend mode。

## 4. 其他场景实现

文章、关于、归档使用带透明通道的 WebP 切片和修补底板。切片信息位于各自的 `layers/manifest.json`。组件按原图坐标摆放切片，并用 `transform-origin` 固定连接点。秋日叶片另有图集用于局部和飘落动画。

`src/scripts/scene-layers.ts` 为这些页面延迟加载分层图片。场景进入视野且没有开启减少动态效果时才加载；底板加载成功即添加 `layers-ready`。单个角色图层失败时用原图对应区域的裁剪背景回落，秋日叶片图集失败时隐藏叶片部分，其余分层仍显示并摆动。场景离开视口时给对应场景根元素添加 `scene-paused`，暂停其 CSS 动画。移动端会减少粒子数量：文章细点保留前 80 个，秋日局部叶片保留前 40 个、飘落叶片保留前 12 个，雪景沿用原有的分级裁剪。文章页薄雾改用普通透明叠加，避免整幅横幅做混合模式读取。Swup 切换后需检查共享横幅内的场景是否正常显示。

## 5. 素材生成

源图和生成结果均在 `src/assets/images/` 下，分别放在 `rain-scene/`、`article-scene/`、`autumn-scene/`、`winter-scene/`。脚本保留了人工轮廓、颜色筛选、OpenCV 修补和 WebP 导出逻辑。更换图片时需重新校准坐标、遮罩和锚点。

需要 Python 3、Pillow、NumPy 和 OpenCV。可在独立虚拟环境安装依赖。

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install Pillow numpy opencv-python
python3 scripts/generate-rain-scene.py
python3 scripts/generate-article-layers.py
python3 scripts/generate-autumn-scene.py
python3 scripts/generate-winter-scene.py
```

仅运行需要修改的场景生成脚本。它们会覆盖对应生成素材，运行前后检查差异。主页脚本还调用 `scripts/window_layers.py`。主图图集按每行 4 帧排列，Canvas 代码按该布局取帧。源图尺寸、裁切坐标、图集布局和组件参数必须保持一致。

## 6. 本地运行与验收

```bash
pnpm install --frozen-lockfile
pnpm dev --host 127.0.0.1 --port 4321
# 在另一个终端运行检查和构建
pnpm check
pnpm build
pnpm preview
```

开发服务通常访问 [http://127.0.0.1:4321/](http://127.0.0.1:4321/)。构建会生成 `dist/`，并运行 Pagefind。GitHub Pages 工作流位于 `.github/workflows/deploy.yml`，推送 main 后触发。

建议人工验收以下项目。

- 主页静置观察至少一个完整漂移周期，再左右移动鼠标，检查整体平移、窗扇联动和回中效果；留意阵风到来时发丝、挂布与雨丝是否同步加快。
- 检查发丝、挂布边缘、窗格和底板是否出现重影、露底、接缝或明显扭曲。
- 在显示设置切换时间与五种天气，检查淡入淡出、刷新后的记忆与作者设计恢复。
- 检查桌面、窄屏、浅色和深色模式，以及首页按钮和导航的可点击性。
- 从首页切换到文章、关于、归档再返回，检查横幅、动画和资源加载；滚动到底部再回来，确认副图动画离屏暂停后能恢复。
- 可在开发者工具中屏蔽单张图层图片，确认失败图层退回静态裁剪、其余图层继续运动。
- 开启系统减少动态效果，确认静态降级可用。检查浏览器控制台及图片请求，观察性能和内存。

## 7. 后续优化建议

本轮已完成：
- 观感与加载：阵风调度、鼠标阻尼、分组降级、挂布提帧、天气淡入淡出、雨雪分层与多轨迹、细节打磨、副图离屏暂停与移动端粒子裁剪。
- 性能（针对网页端卡顿）：整屏 `mix-blend-mode`（调色/光效/文章薄雾）改为普通透明叠加，静态图层保留 CSS 滤镜，画布绘制时调色并缓存稳态调色帧（稳定光照下不再逐帧 `ctx.filter`，过渡期回退直绘过滤）；移除 `backdrop-filter`；云层改成合成器平移并与薄雾合并；`--scene-wind` 不再高频写入；窗扇摆动改用 `rotate` 属性；窗光拆成小块并在关闭时隐藏。在 headless Chrome（软件渲染，最悲观环境）中主页帧率由约 30 提升到 60.1～60.2（p95 16.7～16.8ms），主线程 TaskDuration 由约 2.0s/4s 降到约 0.8s/4s，文章页约 60，关于/归档约 58～60，移动端约 60，均无页面错误。

仍需在真实设备上测量首屏加载、帧率和内存，重点观察移动端低端机上的粒子数量与 Canvas 绘制开销。后续改动请避免重新引入：整屏混合模式、整屏或画布上的 CSS `filter`、稳态下逐帧 `ctx.filter`、动画自定义属性的逐帧写入、大面积 `backdrop-filter`。可进一步改进局部遮罩和修补质量，以及光照在各图层间的一致性。调大摆幅时先检查极端帧和图层边缘。整体漂移应保持等比例平移并留足画面边缘，避免拉伸整张图。保留减少动态效果支持和设置持久化。

后续 AI 应依据任务范围修改，保留用户原画风和现有内容。修改后运行检查和构建，说明实际验证范围。未经用户要求不要提交、推送或部署。

## 8. 交给下一位 AI 的任务说明

可以将以下内容与本文一起发送给接手者。

> 请先阅读 `docs/SCENE_HANDOFF.md` 并核对当前代码和工作区改动。针对我指定的问题优化动态博客。保留二次元画风、主图整体左右平移和独立图层运动，避免整图拉伸或扭曲。先验证实际页面表现，再调整幅度和性能。完成后说明修改位置、验证结果及仍需人工确认的事项。
