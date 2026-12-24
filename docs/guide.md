# 纸间编辑室使用说明

## 本地 Web 工作台

已有本项目环境和 `frontend/dist/` 时，在项目根目录执行以下命令。

```bash
source .venv/bin/activate
pipeline serve
```

打开 [http://127.0.0.1:8000](http://127.0.0.1:8000)，FastAPI 同时提供页面、[API 文档](http://127.0.0.1:8000/api/docs) 和归档文件。可用 `pipeline serve --host 127.0.0.1 --port 8080` 指定监听地址和端口。按 Ctrl+C 停止。此工具供个人本机使用，未设置登录限制，包含实际发信、修改文件和删除语料的能力，请保持默认本机监听。

### 首次安装或升级

先按下文安装 Python 环境、Chromium 与中文字体。仓库不跟踪构建目录，首次使用网页还需 Node.js 22.12+ 和 npm。在项目根目录执行一次生产构建。

```bash
uv sync --locked --extra dev --python 3.12
source .venv/bin/activate
pipeline init
(cd frontend && npm ci && npm run build)
pipeline serve
```

`npm run build` 先执行 TypeScript 类型检查，再用 Vite 打包。之后只需启动 `pipeline serve`，无需常驻 Node 进程。界面插画随前端本地加载，见[素材说明](../frontend/ASSETS.md)。原有 CLI 命令及 GitHub Actions 不依赖前端构建。

### 安装 Edge/Chrome 一键同步扩展

扩展使用 Manifest V3 和原生 JS，直接加载 [extension/](../extension/) 即可，无需安装依赖或单独构建。请使用默认端口 `8000`。**点击填表会把图片传给目标平台的上传控件。请先确认登录的账号。扩展不会点击发布、发表、群发或保存草稿。**

1. 在[审核与发布](http://127.0.0.1:8000/#archive)底部点「启用一键同步插件」，复制扩展目录的绝对路径。若稿件为空，可直接在项目根目录找到 `extension/`。
2. 在同一浏览器打开下表对应地址，打开开发人员模式，选择**包含 manifest.json 的整个 extension 文件夹**。只需装一次。
3. 保存手头的修改并刷新审核页。看到「一键填入小红书」或「一键填入微信公众号」即已连接。日后扩展代码有更新，在扩展管理页点重新加载，再刷新工作台和平台编辑页。

| 浏览器 | 地址栏输入 | 选择目录 |
| --- | --- | --- |
| [Edge](https://learn.microsoft.com/en-us/microsoft-edge/extensions/getting-started/extension-sideloading) | `edge://extensions` | 左下「开发人员模式」→「加载解压缩的扩展」 |
| [Chrome](https://developer.chrome.com/docs/extensions/get-started/tutorial/hello-world#load-unpacked) | `chrome://extensions` | 右上「开发者模式」→「加载未打包的扩展程序」 |

![Edge 扩展页，左下开启开发人员模式，右上加载解压缩的扩展](edge-extensions.png)

![Chrome 扩展页，右上开启开发者模式，左下加载未打包的扩展程序](chrome-extensions.png)

**第一次填表**

- 小红书先保存卡片排序和改字。点「一键填入小红书」，核对上传的图片顺序、标题、正文和话题。上传控件接收了文件后，仍要等平台完成上传。必要时在平台编辑器中点选具体话题。
- 微信公众号会优先使用已打开的图文编辑页。停在首页或列表时，按右上提示手动点「写新图文」，打开后自动续填标题、作者、摘要和排版正文。等待有效期 10 分钟，关闭等待卡片可取消。仅在能定位到唯一的专用封面控件时传入横图，否则在提示卡中下载横图或方图手动选用。
- 通过右上浮窗或审核页「查看同步详情」核对每项结果。平台改版、编辑器过滤样式或未登录都可能需要人工补填。页面未加载完可点「重试填表」。也可以用图片管理或公众号封面区的「打开本地目录」拖入原图，搭配原有复制按钮完成。该目录功能只接受本机回环直连，需要本机有桌面文件管理器。

浏览器工具栏的「纸间同步助手」显示本地服务状态和最新稿件，可重填最近一次同步内容。最近一份文案和图片缓存在浏览器扩展本地存储中，大图超出存储配额时仅保留文案和本机图片地址，重填时要保持本地服务在线。新同步替换上次缓存。自动续填仅用于本次请求，完成后刷新页面不会自动重填。填表不登记发布状态，正式发稿后请另行记录复盘。

### 爆款学习与选题排序

打开[爆款学习](http://127.0.0.1:8000/#skills)，为小红书、抖音、微信公众号、知乎分别建立样本库。样本和每个平台的最新一份写作规则保存在 `data/vault.db` 的 `viral_samples` 和 `platform_skills` 表里。

1. **收集样本。** 更新扩展后，在 `edge://extensions` 或 `chrome://extensions` 重新加载「纸间同步助手」，确认新增站点权限，刷新平台网页。点击「批量收进爆款学习库」会按赞数收录屏幕内可见作品，不自动翻页。详情页可补充已加载正文，建议先展开全文。平台未显示赞数时按 0 记录，可手动修正。
2. **导入或粘贴。** 支持 UTF-8 CSV、JSON 数组和含 `data` 数组的 JSON 文件。表格粘贴顺序为标题、点赞数、正文、链接，用 Tab 分隔，不含表头。只贴标题时每行一条。未指定平台则使用当前页签。相同来源链接或同平台同标题只保留一条，重复收录可补齐正文并更新较高的互动数。
3. **学习与复核。** 同一平台至少 5 条后点击「让 AI 从当前样本学习爆款模式」。按点赞降序、同赞最新取前 50 条。请求会把样本标题、正文前 500 字、互动数和标签发送给当前配置的模型，可能计费。只导入有权使用的资料。学习成功后覆盖该平台旧规则，失败保留原版。可以手动编写或修改 5–8 条标题公式及示例、开头和节奏等规则、关键词和 400 字内的写稿指令。
4. **写稿。** 初稿和二轮润色会使用主投平台的写稿指令。初稿另外按选题和素材关键词匹配同平台标题、标签及正文节选，相关度相同时优先高赞，最多引用 3 条作写法参考。小红书大字报、多页卡片和 `auto` 共用小红书规则，抖音、公众号和知乎各用自己的规则。未保存规则的平台和微头条沿用 `config/benchmarks.yaml`。模拟稿不调用模型。大字报要求点明主体或场景，模型回包会检查常见截断、空指代和无效高亮。发布前仍需人工通读。
5. **筛选热点。** 保存任一平台规则后，[热点雷达](http://127.0.0.1:8000/#radar)默认按契合度排列，也能切回时间排序。各平台关键词合并去重，正负冲突的词抵消。起点为 50，每命中一个不同主题词加 25，每命中一个不同降权词减 25，范围 0–100。分数表示文字匹配程度，不能预测流量。手动和每日采集会在每个来源取数上限前优先选择高分条目。历史素材按最新规则重排。「按已学爆款关键词一键填入筛选」只填本次手动采集的包含词和排除词，不改变每日勾选。

CSV 表头可用 `标题,正文,点赞,评论数,标签,链接`，也支持 `title`、`desc`、`content`、`liked_count`、`likes`、`note_url` 等字段。以下 JSON 仅演示格式，数字为示例。

```json
[
  {"platform":"xiaohongshu","title":"我领的优惠券怎么又过期了？","desc":"领券时有多积极，结账时就忘得有多干净。","liked_count":"1.2万","comments_count":25,"tags":["消费"],"note_url":"https://example.org/post/1"}
]
```

### 热点雷达和五平台二创

1. 打开[热点雷达](http://127.0.0.1:8000/#radar)，勾选要追踪的来源。勾选自动保存，清空即可暂停每日采集。想马上更新时点「立即采集选中源」。包含词和排除词只用于手动采集，多个词用逗号分开，匹配标题、摘要、正文或热评，排除词优先。展开采集明细可看各源新增数和失败原因。
2. 也可以点「手动粘贴爆款」，每行输入一条热评。升级扩展时，在 `edge://extensions` 或 `chrome://extensions` 重新加载 `extension/`，确认新增站点权限，刷新文章页。在小红书笔记、知乎问题或回答、微信文章右下角点「收进热点雷达」。先展开需要的正文和评论，扩展仅在点击时读取已加载内容。小红书搜索和发现页按点赞数批量收录屏幕内笔记，再进入详情收录可补全正文和最多 8 条评论。
3. 按来源、状态和时间筛选。页面默认只看待处理，页签数字为各平台待处理数。未提供原始发布时间的素材显示「发布时间未知」。点素材右侧的目标平台或「更多平台」，顶部显示进度。完成后点「审核与发布」直达目标稿件。小红书大字报共用 1 张图，多页模式共用 5–7 张图。
4. 雷达页生成的稿件只归档、不发邮件。需要离线校验流程和排版时勾选「模拟生成」。未勾选时会将所选一条的标题、正文、热评和来源信息交给配置的模型，可能计费。对标范例只参考写法。Reddit 原题保留在出处，模型按国内生活语境重写，发布前请核对事实、出处和引用权限。
5. 生成成功后素材移到「已用」，模拟稿也算。需要再次改写可在「已用」直接选另一目标或恢复待处理。失败不会消耗素材。忽略可撤回，删除素材不影响已有稿件。数据和上次采集结果在 `data/vault.db` 的 `radar_items`、`radar_fetches` 中，按链接去重，无链接按平台、标题和正文去重。

雷达的勾选按来源名保存在 `data/vault.db` 的 `radar_schedule` 表中。首次使用和点击「恢复默认」时，取[方向与配置 → 信息源](http://127.0.0.1:8000/#settings/sources)中启用的来源。来源改名后请重新勾选。雷达勾选不改写 [sources.yaml](../src/pipeline/defaults/sources.yaml)，不影响日常写稿和 GitHub Actions。新增来源可以指定 `platform`，留空按名称和域名推断。升级已有自定义配置时，`pipeline init` 会保留原文件，可对照[示例配置](../src/pipeline/defaults/sources.yaml)补充来源。

- 「平台热榜」可以分别勾选知乎、微博、抖音、百度热搜、今日头条、百度贴吧、豆瓣讨论和 B 站。新增热榜默认不加入日常采集。下方点对应页签查看该平台的待处理素材。豆瓣页签同时包含讨论、书评和影评，书评和影评仍在上方的「社区热议」单独勾选。
- 知乎、抖音、今日头条、贴吧、豆瓣讨论和 B 站使用本机 [DailyHotApi](https://github.com/imsyy/DailyHotApi)（端口 `6688`）。百度热搜采用 [60s 公共实例](https://docs.60s-api.viki.moe/7306811m0)，微博可选本机 `/weibo` 或 `https://60s.7se.cn/v2/weibo`。公众号请换成自己的 WeWe-RSS 订阅地址。只提供摘要的源可按需开启 `extract_text`，也可通过扩展补充原文。
- 三个 Reddit 来源默认不勾选。可在 `.env` 填写 `REDDIT_USER_AGENT` 标明自己的客户端信息，重启生效。先请求各版当日热门 JSON，失败时尝试同版 RSS。公共访问受站点限制，RSS 可能缺少分数和日期。两者都失败时请查看该源提示，或直接手动粘贴素材。详见 [Reddit 数据接口说明](https://support.reddithelp.com/hc/en-us/articles/16160319875092-Reddit-Data-API-Wiki)。

#### 每日更新爆款样本与自动学习

在[爆款学习](http://127.0.0.1:8000/#skills)切换平台，顶部可以查看最近一次新增、更新、重复数和学习结果。每个平台可独立选择「入选样本有变化时学习」「累计新增 5 条再学习」「只收录」或「暂停」。新安装默认只收录，启用自动学习后会向当前模型发送样本节选，可能计费。

- 小红书、抖音和公众号使用[墨鱼数据公开预览榜](https://www.moyudata.com/hot/xiaohongshu)，收录近 30 天精选中明确标有至少 100 个赞的标题和可见摘要。小红书交替补充生活与教育榜，公众号交替补充教育与科技榜。榜单可能连续多日相同，公开预览没有单篇原文链接。缺少正文时仅分析标题。
- [知乎日报](https://daily.zhihu.com/)取昨日有点赞的精选文章、原文链接及前 500 字。库内不足 5 条时多读一天。互动数是日报内的点赞和评论，与原回答赞同数分开看。
- 自动收录沿用链接或同平台同标题去重。自动学习和手动学习共用按点赞排序的前 50 条，至少需要 5 条。入选内容相同、只有赞数或名次变化时跳过。每个平台每日最多发起一轮自动学习，失败保留已收录样本和旧规则。手动编辑保存 Skill 会把该平台的自动学习切换为只收录，可在页面重新开启。

Ubuntu 本机执行一次 `bash services/install-skills-timer.sh` 安装独立的 systemd 用户定时器。每天北京时间 **07:30** 运行，不用打开浏览器、登录平台或保持终端开启。关机错过时开机补跑一次。写作规则生效后，生成与雷达自动读取。此任务不生成稿件、不发信、不发布。

```bash
pipeline skills-daily --collect-only       # 立即更新一次，不调用模型
pipeline skills-daily                      # 按各平台当前策略执行
systemctl --user list-timers zhijian-skills.timer
journalctl --user -u zhijian-skills.service -n 20 --no-pager
systemctl --user disable --now zhijian-skills.timer  # 停用
systemctl --user enable --now zhijian-skills.timer   # 恢复
```

#### 本机开机启动与雷达定时采集

安装下方用户服务后，DailyHotApi 和纸间编辑室分别只监听本机 `127.0.0.1:6688` 和 `127.0.0.1:8000`。雷达每天北京时间 **08:00** 独立执行 `pipeline radar-daily`，读取最新勾选，去重入库，不写稿、不发邮件。无需保持浏览器或终端打开。关机错过时，下次启动会补采一次当时能访问的榜单。勾选旁的时间、条数和错误信息来自最近一次采集。

在新的 Ubuntu 环境部署时，先按上文安装项目、初始化并构建前端。使用 Node 22，在项目根目录执行以下命令。首次切换前请先关闭手动启动的同端口服务。已安装的机器无需重复执行。

```bash
npm ci --prefix services/dailyhot
bash services/install-user-services.sh
```

[安装脚本](../services/install-user-services.sh)会使用当前 Node 和项目的绝对路径，安装 systemd 用户服务，并启用当前用户的 linger，让用户服务可以在登录前启动。迁移项目或更换 Node 版本后需重新运行脚本并重启相关服务。

```bash
systemctl --user status dailyhot-api.service zhijian-studio.service
systemctl --user list-timers zhijian-radar.timer
journalctl --user -u zhijian-radar.service -n 30 --no-pager
```

只关闭定时器可执行 `systemctl --user disable --now zhijian-radar.timer`，恢复用 `systemctl --user enable --now zhijian-radar.timer`。手动采集仍可用。

#### 审核和导出

「今日工作台」也可打开「五平台二创」。该开关默认关闭，原有日常生成和 GitHub Actions 无需调整。旧稿缺少扩展字段时仍可查看原有内容。各平台有未保存修改时会标红点，切换平台可保留本期的修改，请分别保存。

| 页签 | 审核要点 |
| --- | --- |
| 小红书 | 调整图文、首评和卡片顺序。改图后抖音和微头条共用新的原图。 |
| 抖音图文 | 编辑 60 字以内的钩子、3–5 个话题、配乐建议和置顶评论，下载整组卡片 ZIP。 |
| 知乎 | 编辑 50 字以内的问题，切换回答预览和 Markdown，单独复制问题、回答源码或富文本。 |
| 微信公众号 | 检查摘要、图文排版和封面。主投公众号时自动生成横图、方图，其余稿件在首次进入时按需制作。 |
| 今日头条 | 编辑 150–400 字微头条，选 1–3 张配图，按选择顺序打包下载。 |
| 邮件预览 | 展示最近保存的版本。五平台稿件的 `publish.zip` 额外包含 `douyin.txt`、`zhihu.md` 和 `toutiao.txt`。 |

命令行可用以下示例。把 `12` 换成 `GET /api/radar` 返回的素材编号，`--radar-id` 与 `--idea-id` 不能同时使用。可选目标为 `auto`、`xhs_spark`、`xhs_cards`、`douyin`、`zhihu`、`wechat`、`toutiao`。指定雷达编号时跳过采集与语料抽选。未指定雷达、目标为 `auto` 时保持原有生成方式。

```bash
pipeline run --radar-id 12 --target-platform zhihu --dry-run --mock-llm
pipeline run --mode nostalgia --target-platform douyin --dry-run --mock-llm
```

### 挑选话题或故事

从 [选题库](http://127.0.0.1:8000/#ideas) 或工作台的「从选题库挑选」进入。首次建库提供 **1,000 条中文题材**，含[原有 36 条](../src/pipeline/defaults/ideas.json)与[新增的 964 条](../src/pipeline/defaults/library)。每条都有具体情境、开放问题、标签和推荐模板。原始数据库升级只追加一次新题包，保留已有编号、收藏与编辑记录。已删除的老题不会因升级而恢复。

| 分类 | 条数 | 如何展开 |
| --- | ---: | --- |
| 讨论话题 | 250 | 生活场景中的两难选择，邀请读者分享做法 |
| 哲理短句 | 250 | 原创短句配生活实例，讨论它的适用范围，不冒用名人署名 |
| 观点交锋 | 250 | 一条待辩的主张和一个反例，先讲支持理由再呈现反方 |
| 故事情节 | 250 | 虚构微故事，带人物、情节与转折 |

**每日推荐**按北京时间从库中每类取两条，共 8 条。库内容不变时，当天刷新结果一致，初始满库轮换 125 天才走完一轮。增删记录会改变轮换顺序。无需联网、密钥或常驻服务，推荐不会新增记录。检索关键字、标签或准确编号（如 `#2`）会从今日推荐转到全部，分类内搜索只查该类。「全部」按编号倒序展示，可直接跳页。

**每日扩库**是独立的可选功能，默认关闭。要启用，请在本地 `.env` 设置 `IDEAS_DAILY_AI=1` 并配置 `LLM_API_KEY`、`LLM_MODEL` 和可选的 `LLM_BASE_URL`，重启 `pipeline serve`。服务启动时检查当天，持续运行时在北京时间零点检查。一天最多尝试一批 8 条，不追补停机的日期，可能产生模型费用。模型仅收到日期、场景引子、关注方向与禁用话题，不上传个人题库。整批须通过结构和类别数量校验，过滤禁用话题及标题或正文重复项后入库。按去除标点和空格后的文字比对，近义选题仍需人工判断。当天失败会显示状态，次日再试。设回 `0` 并重启可关闭。扩库不发信，不触发写稿，不改 GitHub Actions。


1. 切换卡片与列表视图，按题材、收藏、关键词或标签筛选。「随机看看」只从当前结果里选取。点击封面或标题读完整梗概、复制、编辑或删除，点书签收藏。
2. 点击「用这个选题」回到工作台。可改写今日选题、换模板。此时只使用选中的梗概与问题，继续遵守人设、口吻和禁用话题，跳过自动轮换、新闻采集和随机语料抽选。「取消选题」可返回原来的表单。
3. 点击「立即运行」才会生成。离线模拟会把原梗概排成样稿，需要模型扩写时关闭「模拟生成」。工作台内的选择在刷新页面后清空，已保存的选题、收藏和稿件保留。

编号也可用于命令行。例如用第 2 条梗概离线试排，使用 `--topic` 可改写标题或指定角度。

```bash
pipeline run --idea-id 2 --dry-run --mock-llm
```

选题单独存放在 `data/ideas.db`，首次运行 `pipeline serve` 或 `pipeline init` 时创建。`pipeline init --no-seed` 可建空库。以后初始化不会恢复已删选题。备份时一并保存这个文件。选题库多页稿记录为 `idea`，单图稿记录为 `spark`。`sources.json` 保留题材快照。

### 共鸣大字报 · 单图短帖

在**今日工作台 → 共鸣大字报**直接运行，也可先从选题库选中一条，再选「共鸣大字报」。[查看 1080×1440 示例原图](spark-example.png)。

```bash
pipeline run --mode spark --dry-run --mock-llm
pipeline run --mode spark --idea-id 2 --dry-run --mock-llm
```

- 每期只有一张 `viral_quote` 大字报，含一处荧光笔高亮。小红书有 3 个备选标题、20–80 字的口语正文、话题与两条首评。公众号保留两个短小节，首次查看公众号封面默认用极简杂志风。
- **审核与发布 → 小红书**中输入 `原来==放假前一晚==比放假还快乐`，或选中文字后点「高亮选中文字」。大字句 8–22 字，四个等号不计数。随机底色可换成鹅黄、薄荷绿、樱花粉、浅天蓝或暖米白。笔记详情和发现页会实时预览。
- 「保存并重绘」只保存改图并更新 PNG、邮件预览与 ZIP。标题、正文也有改动时，可点底栏「保存修改」一起保存。两种操作都不会调用模型或发信。
- 写法按生活微共鸣、脑洞搞笑提问、集体怀旧、日常轻争议循环。本地成功归档一次推进一格，包括模拟与预演，改图不推进。进度保存在 `data/vault.db` 的 `spark_rotation` 表。模拟稿使用离线样例，关闭模拟后可结合语料和新闻，或用 `--topic` 指定主题。
- GitHub Actions 可手动选择 `spark`，仍只在正式投递成功后持久化云端状态。日常 `auto` 排期、权重与 21 套多页模板保持原有设置。

### 卡片样式

[查看 12 套新增模板的封面总览](templates-12.jpg)

今日工作台和审核页都可点击「预览模板」，在 21 套样式里按分类筛选。点「本次新增」可单看 12 套新模板。可切换封面、第一张正文与结尾页来比较排版。工作台使用示例文案或选题库原始梗概，审核页使用当期已归档的卡片文案。预览与导出共用 HTML 模板，浏览器与服务器的可用字体可能不同。选模板后仍需点「立即运行」或「重新渲染」才会写入 PNG。

| 配置值 | 名称 | 适合的内容 |
| --- | --- | --- |
| `whale` | 深海鲸歌 | 独处、情绪与想象 |
| `vinyl` | 黑胶唱片 | 音乐、回忆与旧时光 |
| `botanical` | 植物图鉴 | 生活观察、成长与感悟 |
| `chess` | 黑金棋局 | 博弈、选择与反方观点 |
| `pop_comic` | 波普漫画 | 吐槽、反转与幽默段子 |
| `porcelain` | 青花瓷韵 | 传统工艺、器物与文化 |
| `latte` | 咖啡时光 | 日常随笔、朋友间的对话 |
| `pixel` | 像素童年 | 童年故事、游戏与旧科技 |
| `moonrise` | 月下灯影 | 节日、故乡与东方故事 |
| `blueprint` | 工程蓝图 | 科技、原理与方法拆解 |
| `postcard` | 旅行邮笺 | 旅行见闻与异地思念 |
| `swiss` | 瑞士海报 | 短句、宣言和鲜明主张 |
| `editorial` | 极简杂志 | 资讯、深度解读 |
| `retro_paper` | 复古纸张 | 老物件、怀旧随笔 |
| `playful` | 轻快卡片 | 幽默、生活趣事 |
| `cinema` | 午夜放映 | 有悬念的短故事 |
| `ink` | 水墨山川 | 哲思、散文 |
| `notebook` | 手账便签 | 读书笔记、个人感悟 |
| `debate` | 红蓝对谈 | 两难选择、观点讨论 |
| `gazette` | 黑白报刊 | 城市观察、旧闻 |
| `coast` | 落日海岸 | 旅行、人与关系 |

### 一期稿件的操作流程

1. 在**今日工作台**选择模式、临时选题和模板。默认开启「仅生成不发信」和「模拟生成」。切换模板只影响本次运行。关闭模拟后将使用实际采集和模型，关闭仅生成后需确认投递。后台运行期间可切换页面，工作台轮询阶段与日志。单个本地进程一次执行一个生成任务，只在内存保存最近一次任务状态，重启后归档仍在。
2. 在**审核与发布**按日期和同日旧版本选稿。收起历史列表可以扩大编辑区。顶部可切换五个平台和邮件预览。当前期次内切换平台会保留编辑中的文案，红点提示有待保存的内容。稿件和复盘各自保存，换期或离开前请分别保存。
3. 卡片使用独立的 `draft.json` 卡片文案。选择新模板并点「重新渲染」只重排这组卡片，更新邮件和 ZIP，不请求模型。保存或重绘会更新选中的那一版，不会另建期次。旧版没有记录方向、字体或署名时会读取当前配置。
4. 在邮件页核对预览和收件地址。「重新发送到我的邮箱」须再次确认，**即使模拟稿也会真实投递**，补发不重复增加使用次数。修改 `.env` 后请重启服务。
5. **灵感语料库**直接管理 `data/vault.db`。拖放文件后先检查预览及重复数，再确认导入。重置使用次数还会清空最近使用时间。**方向与配置**支持可视化或 YAML 编辑方向、来源和敏感词。三个文件分别保存，通过后端校验后替换本地文件。本地变更不会自动写入远端仓库。

### 删除单期稿件

在「审核与发布 → 历史期次」点日期右侧的垃圾桶，核对时间和标题后点「确认删除」。本期文件与已保存的复盘记录（`metrics.json`）会移入项目的 `data/trash/`，并从工作台和复盘统计移除。回收目录保留在本机，仍占用磁盘空间。同日其他版本、语料库和平台上已发布的内容不受影响。

### 发布前检查与多平台复制

打开[审核与发布](http://127.0.0.1:8000/#archive)，左侧编辑，右侧对照手机效果。窄屏上点底部的「手机预览」。预览里的互动数据和其他账号仅作示意。切换「备选标题」后保存，会将所选标题放在首位，邮件和 `publish.zip` 一并更新。

#### 小红书

1. 拖动缩略图排序，或点「设为封面」。触屏长按后拖动，也可聚焦缩略图，按空格抓取，再用方向键移动、空格放下。手机轮播即刻更新顺序。点「保存修改」后按新位置重绘受影响的页，刷新封面、页码与结尾样式。点击单张图改字，点「保存并重绘」立即更新该图。切换整套模板使用「重新渲染」。
2. 对照「笔记详情」和「发现页双列」比较标题与封面。标题限 20 字，多页笔记正文限 1000 字，单图短帖正文限 20–80 字、1–3 句。点击话题胶囊可选中或移除，也可以添加新话题。展开「发布辅助设置」可选首评查看评论效果，独立复制首评、短动态。旧期次不会自动补写缺失的首评和短动态。
3. 下载卡片 ZIP 并解压。「一键复制」包含标题、正文和选中的话题。「复制并去小红书发布」还会打开[小红书创作服务平台](https://creator.xiaohongshu.com/publish/publish)。在那里上传图片、粘贴并人工发布，完成后可在工作台点「标记为已发布」。浏览器拦截弹窗时可点击提示中的链接。

#### 微信公众号

1. 文章标题限 64 字，摘要限 120 字。旧稿默认使用当期卡片署名和导语前 120 字。作者、摘要、原创标记和排版主题随稿保存到 `sources.json` 的 `wechat` 字段。原创开关仅作本地提醒，正式声明需在公众号后台操作。
2. 首次进入本期公众号页会按需生成头条横图（900 × 383）和次条方图（500 × 500）。封面大字留空则跟随主标题。改标题或封面样式后点「重新渲染」或「保存修改」，在「订阅号消息流」对比两种版式。可单张下载，也可用底部按钮下载两张图的 ZIP。文件位于当期 `wechat/` 子目录，同日再次生成时跟随原稿进入历史版本。
3. 切到「Markdown 源码」修改正文，保留导语、2–8 个 `## 章节` 和独立成段的结尾提问。标题在上方独立编辑。阅读时长按每分钟约 400 字估算。在「文章阅读页」比较纸间杂志风、极简黑灰和墨绿专栏。
4. 「复制 Markdown」包含标题。「一键复制公众号富文本」只复制正文，同时写入带内联样式的 HTML 和纯文本，可直接粘贴到[微信公众平台](https://mp.weixin.qq.com/)。标题和摘要独立填写。展开「文中插图」可查看、复制或下载本期卡片。富文本和图片复制请使用允许访问剪贴板的本机浏览器，粘贴后在平台内预览确认。

#### 敏感词体检

小红书扫描标题、正文、标签、首评、短动态和卡片文字。微信公众号扫描标题、作者、摘要、封面大字和正文。点命中数展开高亮位置，逐项或批量替换后核对并保存。没有替换建议的词需人工复核。

在[方向与配置](http://127.0.0.1:8000/#settings)的「敏感词词库」管理 [config/sensitive_words.yaml](../src/pipeline/defaults/sensitive_words.yaml)。`words` 列表中的每项有 `category`、`word` 和可选的 `replacement`。按原文字面匹配，同一位置优先取长词。内置 74 条编辑提示，可能漏报或误报，不能判断平台是否限流。所有替换都应核对事实和语义。

### 登记发布与复用结构

1. 手动发布后，在对应平台下展开「发布状态与数据复盘」，登记发布时间（北京时间）和指标。小红书可填曝光、点赞、收藏、评论、涨粉，公众号可填阅读、点赞、在看、转发、新增关注。复盘单独保存，状态仅在本地记录，不会自动发布或拉取账号数据。公众号按登记时的头图模板统计，缺少头图时沿用当期卡片模板。
2. 在[数据复盘](http://127.0.0.1:8000/#metrics)切换平台，比较生成模式及发布时模板的平均表现。仅已发布的记录参与统计，空白指标不参与该指标的平均，填 0 则计入。尽量在发布后相同时间回填，并结合样本数判断。不同选题、发布时间也会影响结果。
3. 点击历史稿件的「复用此期结构」，确认工作台带入的模式、模板和结构说明。输入新方向或留空更换素材。本次留空跳过 `manual_topic`，略过参考稿采用的新闻链接和语料编号。选题库模式会优先匹配同类新题材，也可手动挑选。模型收到标题写法、各段字数、章节及卡片节奏，不会收到旧稿全文、复盘笔记或指标。模拟生成只验证流程与排版，使用固定示例。生成成功后本次结构参考自动清除。

复盘保存在 `data/vault.db` 的 `publish_metrics` 表，按期次和平台唯一。同日再次生成时，原记录会跟随原稿迁移到对应历史版本。已发布记录沿用登记时的模板，重新渲染不会改动旧统计。备份时请同时保留 `outputs/` 和 `data/`。

新稿的 `draft.json` 保留 `xhs.titles` 字符串数组，`xhs.title_formulas` 按相同下标对应。新增 `xhs.first_comments` 和 `xhs.short_post`。新稿和旧稿分别按生成及归档模型验证。可在 [API 文档](http://127.0.0.1:8000/api/docs) 查看单卡修改、词库扫描、复盘增删改查与统计接口。单卡页码从 1 开始。

### 前后端独立开发

在项目根目录打开两个终端。后端无需已有 `dist`。Vite 将 `/api` 与 `/outputs` 代理至本机 8000 端口。

```bash
# 终端一
source .venv/bin/activate
pipeline serve

# 终端二
cd frontend
npm ci
npm run dev
```

使用 Vite 输出的本地地址，通常为 [http://127.0.0.1:5173](http://127.0.0.1:5173)。在 `frontend/` 可运行 `npm run typecheck`。更改前端后重新执行 `npm run build` 即可更新生产版。若启动后才首次构建，需要重启服务。

## 先看效果

在项目根目录运行以下命令。本机已有 `.venv` 和浏览器时可以直接开始。

```bash
source .venv/bin/activate
pipeline init
pipeline run --dry-run --mock-llm
```

用浏览器打开 `outputs/YYYY-MM-DD/email_preview.html`。这条命令离线运行，无需密钥。想固定查看磁带样稿，追加 `--mode nostalgia`。

| 产物 | 用途 |
| --- | --- |
| `email_preview.html` | 单文件审稿页，缩略图已内嵌，含两组备选标题和素材来源 |
| `publish.zip` | 邮件附件，含 `cards/01.png` 起的全套 1080×1440 原图、`article.md`、`xhs_post.txt` 和已启用的插图 |
| `draft.json`、`sources.json` | 整套结构化稿件、选题角度、引用编号对应的材料快照和模拟标记 |
| `versions/` | 当天重跑时保留的旧版，以换版时间命名 |

### 从新环境安装

需要 Python 3.11+，以下命令面向 Linux / Bash。可用 [uv](https://docs.astral.sh/uv/) 按 `uv.lock` 安装。

```bash
uv sync --locked --extra dev --python 3.12
source .venv/bin/activate
PLAYWRIGHT_BROWSERS_PATH=0 playwright install --only-shell chromium
# 首次在纯净 Ubuntu / Debian 上运行时安装系统依赖
playwright install-deps chromium
sudo apt-get install -y fonts-noto-cjk fonts-noto-color-emoji
pipeline init
pipeline run --dry-run --mock-llm
```

也可以用 `python3 -m venv .venv && source .venv/bin/activate && python -m pip install -e '.[dev]'` 代替前两行。系统依赖已齐时可略过安装系统包的两行。Chromium 安装在环境内。复用已有浏览器可在 `.env` 设 `CHROMIUM_EXECUTABLE_PATH`。中文字体优先读取配置的字体名，再尝试 Noto CJK、苹方、微软雅黑等。重新装过 Playwright 后需安装对应版本的浏览器。

## 调方向与来源

修改 [config/direction.yaml](../src/pipeline/defaults/direction.yaml) 中的 `direction`、`interests`、`persona`、`tone` 和 `banned_topics`。未从选题库手选时，临时选题优先级为 `--topic`、`manual_topic`、自动选题。只写一次建议用命令行或 Actions 输入框。YAML 里的主题会持续生效，写完请清空。

| 模式 | 原料 | 自动模板 |
| --- | --- | --- |
| `hot` | 1–3 条新资讯 | `editorial` 杂志风 |
| `nostalgia` | 1 条怀旧、段子、金句或随笔 | `retro_paper` 旧纸与磁带插画 |
| `hybrid` | 1–3 条新资讯和 1 条语料 | `playful` 轻快插画 |
| `spark` | 手选题材、生活语料、热点或日常观察 | `viral_quote` 极简大字报（手动选择模式） |

- `--mode auto` 先看上海时间的 `schedule`（周一到周日为 1–7），未指定的日子按 `weights` 抽选。把 `schedule` 设为 `{}` 即完全按权重轮换。可用 `style` 强制模板，或改 `style_by_mode`。
- 新闻按人工主题、近期关注词和时间排序，最多提供 6 条候选。语料按主题、冷却期、匹配度、上次使用时间及次数选取。缺新闻时自动模式可转语料专题。人工题只有新闻匹配时可转热点。强制指定模式时缺少所需材料会报错。
- [config/sources.yaml](../src/pipeline/defaults/sources.yaml) 默认启用 V2EX、豆瓣书评和影评、机核、少数派、爱范儿。RSS 与 Atom 都用 `kind: rss`。将示例热榜换成实际可访问的 DailyHotApi 地址并设 `enabled: true`，接受 `{"data":[{"title":"…","url":"https://…","desc":"…","timestamp":…}]}` 或直接返回数组。Actions 的本机地址指向云端运行器。
- 允许抓取的站点可打开 `extract_text` 提取网页段落。可识别日期的新闻默认只收近 3 天。去重依据为规范化链接或标题指纹，仍需人工核对同一事件的不同报道。禁用话题同时用于关键词过滤和模型提示，不能替代人工审核。

```bash
pipeline run --mode hot --dry-run --mock-llm --live-sources
pipeline run --mode nostalgia --topic "用铅笔给磁带倒带" --dry-run --mock-llm
pipeline run --mode hybrid --dry-run --mock-llm
```

## 积累语料

`pipeline init` 只补齐缺失配置，空库默认添加 [10 条原创示例](../src/pipeline/defaults/seed.json)。新建空库时可执行 `pipeline init --no-seed`。此参数不会删除已录入的条目。

```bash
pipeline vault list
pipeline vault add                           # 交互输入
pipeline vault add --category nostalgia --title "站台票" \
  --content "抽屉里的站台票，比当年那趟车走得更远。" \
  --source "个人手记" --era-or-year 2008 --tags "火车,离别" --mood 温柔
pipeline vault import data/imports/notes.md  # 同样支持 .csv、.json
```

使用 UTF-8。必填 `category`、`title`、`content`，类别为 `funny / philosophy / nostalgia / quote` 之一。可选 `source`、`era_or_year`、`tags`、`mood`。相同正文自动跳过，格式错误会回滚整批。

**JSON** 使用对象数组。

```json
[{"category":"quote","title":"一张便条","content":"今天的风把昨天的票根翻了个面。","tags":["票根","回忆"]}]
```

**CSV** 第一行写字段名。包含逗号的标签列用双引号。

```csv
category,title,content,source,era_or_year,tags,mood
funny,迟到,闹钟响过了，梦还没散会。,个人手记,2024,"上班,闹钟",好笑
```

**Markdown** 每条从独占一行的 `---` 开始，YAML 头后接正文。多条直接接续，正文里不要单独放 `---`。

```markdown
---
category: philosophy
title: 留白
tags: [写作, 时间]
---
留一页空白，给明天改变主意。
---
category: nostalgia
title: 旧车票
era_or_year: 2008
source: 个人手记
---
那张票背后还有铅笔写的电话号码。
```

## 接入模型与邮件

执行 `cp -n .env.example .env`，在本地编辑 `.env`，已有环境变量优先。真实稿件会把选中的候选新闻和语料交给指定模型服务，谨慎导入私密内容。

| 用途 | 配置 |
| --- | --- |
| 文本 | `LLM_BASE_URL`（含网关所需路径，例如 `/v1`）、`LLM_API_KEY`、`LLM_MODEL`。使用兼容 Chat Completions 的模型。网关不支持 JSON 模式时设 `LLM_JSON_MODE=off`，本地依然严格校验 |
| QQ SMTP | `MAIL_PROVIDER=smtp`、`SMTP_HOST=smtp.qq.com`、`SMTP_PORT=465`、`SMTP_SECURITY=ssl`、`SMTP_USER` 填发件邮箱，`SMTP_PASSWORD` 填 SMTP 授权码。其他服务商按其文档改主机、端口和 `ssl` / `starttls` |
| Resend | `MAIL_PROVIDER=resend`、`RESEND_API_KEY`、`MAIL_FROM` 填可用于此收件人的已验证发件地址 |
| 收件人与插图 | `MAIL_TO` 填审稿邮件的收件地址。默认关闭生图。开启 `generate_images` 时需 `IMAGE_MODEL`，接口须返回 `b64_json` PNG。`IMAGE_BASE_URL`、`IMAGE_API_KEY` 留空则沿用文本接口，插图另存 `illustrations/` |

```bash
pipeline run --dry-run     # 调用真实模型，保存预览，不发邮件
pipeline run               # 真实采集、写稿并发邮件
```

`--dry-run` 只跳过邮件，模型和已开启的生图可能计费。`--mock-llm` 跳过所有模型，默认离线，单独使用仍会发送标注“模拟”的邮件。真实采集会写入 `data/vault.db` 的 `news_history` 表。只有真实稿件被邮件服务接受后才写入报道时间、更新 `vault.used_count` 和 `last_used_at`。投递失败可先取本地 ZIP。模型输出不合规、引用无效或卡片无法排下时停止投递。

## GitHub Actions 每日部署

1. 推荐新建**私有仓库**，将本项目作为仓库根目录推到默认分支。提交配置、源码、`pyproject.toml`、`uv.lock` 和 [daily.yml](../.github/workflows/daily.yml)。不要提交 `.env`、环境、输出或本地数据库。
2. 在 **Settings → Secrets and variables → Actions** 配置下表。工作流需要 `contents: write` 来保存历史，确认仓库或组织允许该权限。
3. 如需云端使用自己的语料，把允许上传的文件放在 `data/imports/`，例如用 `git add -f data/imports/notes.md` 单独提交。首次运行有导入文件时从空库开始，此后每次增量导入。只在本地用 CLI 添加的语料不会自动同步。
4. 进入 **Actions → 每日图文审稿 → Run workflow**。默认勾选模拟与预演，可从 Artifacts 下载结果。取消模拟、保留预演可测试真实写稿。两项均取消会实际投递。
5. 将仓库变量 `ENABLE_DAILY_RUN` 设为 `true` 后，定时任务会**每天北京时间 07:17** 真实运行，对应 UTC 的 `17 23 * * *`。只在默认分支触发，高峰时可能延迟。参见 [GitHub 定时触发说明](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)。预演选项只影响本次手动运行。

| 存放位置 | 变量名 |
| --- | --- |
| Secrets | `LLM_API_KEY`，SMTP 用 `SMTP_USER`、`SMTP_PASSWORD`，Resend 用 `RESEND_API_KEY`、`MAIL_FROM`。投递需 `MAIL_TO`，可选 `IMAGE_API_KEY` |
| Variables | `LLM_MODEL`、`LLM_BASE_URL`、`MAIL_PROVIDER`。可选 `LLM_JSON_MODE`、`SMTP_HOST`、`SMTP_PORT`、`SMTP_SECURITY`、`IMAGE_MODEL`、`IMAGE_BASE_URL` |

私有仓库正式投递后把完整数据库存入独立的 `pipeline-state` 分支，包含语料原文及新闻摘要，保留 Git 历史。公开仓库默认不保存跨次状态，只有确认可公开全部数据才设置变量 `PERSIST_PUBLIC_STATE=true`。审稿包在 Actions 保留 7 天，仓库读者可能看到。云端与本地各有自己的历史。

标准 Linux 运行器可以使用 [GitHub Actions 免费额度](https://docs.github.com/en/billing/concepts/product-billing/github-actions)，私有仓库请关注用量和存储。模型、生图和邮件服务单独计费。

## 维护

```bash
python -B -m pytest -q
ruff check --no-cache src tests
```

数据库建表定义见 [storage.py](../src/pipeline/storage.py) 和 [ideas.py](../src/pipeline/ideas.py)。模型契约见 [models.py](../src/pipeline/models.py)。卡片与邮件可直接编辑 [Jinja2 模板](../src/pipeline/templates)。默认主题和来源文件仅在初始化缺少配置时从 `src/pipeline/defaults/` 补齐。

### 设计参考

| 项目 | 取舍 |
| --- | --- |
| [Obsidian Web Clipper](https://github.com/obsidianmd/obsidian-clipper)（MIT） | 参考按页面结构提取素材的方式。扩展使用原生 DOM，用户点击后才将当前页面内容提交给本机雷达或样本库。站点改版可能需要调整选择器。 |
| [DSPy](https://github.com/stanfordnlp/dspy/blob/main/dspy/teleprompt/bootstrap.py) 与 [LangChain](https://github.com/langchain-ai/langchain/blob/master/libs/langchain/langchain_classic/prompts/example_selector/ngram_overlap.py)（均为 MIT） | 对照基于指标的示例筛选和词组重叠检索。样本库只有互动数，缺少统一验证集，采用现有模型一次提炼、SQLite 本地取样和中文双字词匹配，不新增训练或向量数据库依赖。 |
| [TrendRadar](https://github.com/sansan0/TrendRadar)（GPL-3.0） | 参考 Python 采集、筛选和推送分阶段处理。针对[解析失败后材料被标记已处理的报告](https://github.com/sansan0/TrendRadar/issues/1254)，本项目把首次采集和成功投递分开记录。 |
| [RSSHub](https://github.com/DIYgod/RSSHub)（AGPL-3.0）与 [DailyHotApi](https://github.com/imsyy/DailyHotApi)（MIT） | 直接用 feedparser、httpx 消费标准源和热榜 JSON，省去自建聚合服务的运行环境。[部分热榜有访问失败报告](https://github.com/imsyy/DailyHotApi/issues)，默认使用多路订阅，单个来源失败会提示并继续。 |
| [Playwright](https://github.com/microsoft/playwright)（Apache-2.0） | 21 套模板独立编写，使用本地字体、内联 SVG，等字体就绪后按实测高度缩放。 |
| [Chrome 扩展示例](https://github.com/GoogleChrome/chrome-extensions-samples)（Apache-2.0）与 [Wechatsync](https://github.com/wechatsync/Wechatsync)（GPL-3.0） | 参考 MV3 消息传递与分平台适配。针对[微信登录识别反馈](https://github.com/wechatsync/Wechatsync/issues/228)，本扩展只识别当前可编辑控件，不读取登录凭据。按 [Chrome 跨域请求说明](https://developer.chrome.com/docs/extensions/develop/concepts/network-requests)在 Service Worker 读取本地 PNG。 |
| [dnd kit](https://github.com/clauderic/dnd-kit) 与 [SortableJS](https://github.com/SortableJS/Sortable)（均为 MIT） | 排序采用 dnd kit 的 React 组件，由编辑器统一管理缩略图和轮播次序。参考[触屏拖动与滚动冲突的反馈](https://github.com/clauderic/dnd-kit/issues/1955)，鼠标按移动距离启动，触屏长按启动，另支持键盘排序。 |
| [doocs/md](https://github.com/doocs/md)（WTFPL）与 [Juice](https://github.com/Automattic/juice)（MIT） | 参考 Markdown 转公众号排版与 CSS 内联思路。沿用项目现有的 react-markdown 渲染树，对常见标签逐项内联，未引入新的编辑器或 CSS 解析依赖。不同编辑器可能[改变粘贴后的样式](https://github.com/doocs/md/issues/905)。 |
| [Memos](https://github.com/usememos/memos)（MIT）与 [Karakeep](https://github.com/karakeep-app/karakeep)（AGPL-3.0） | 参考标签、收藏与文字检索的交互。本地沿用现有 SQLite 和 React，参考 [Karakeep 的筛选改进](https://github.com/karakeep-app/karakeep/releases)，在 SQLite 中检索和分页，无需独立搜索服务。 |
