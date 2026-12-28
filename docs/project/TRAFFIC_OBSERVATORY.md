# 流量观测台：界面开发与验收记录

日期：2026-12-28。状态：**R11已发布三CI成功但布局反例另列；R11b共享537项及原步骤复验通过，待独立发布**。范围：Vue演示、人工HTTP及验证供给回归、按需加载与来源证据边界。

依据：[开题报告V0.40](../reports/开题报告-V0.40-公开文本.md)、[当前需求](../requirements/current-requirements.md)、[公共契约](../design/contracts-v1.md)。本轮按用户认可的概念图落地，沿用开发分支codex/candidate-flow-adapter的df11af00基线。概念图已人工查看，原图保留本地，不作为运行截图发布。

## R11b：隐藏提示层不再撑宽页面

W3在共享5173按W1原步骤复现概览1077px、回放1035px横向宽度；隐藏的HTML提示宿主仍display:block且保留桌面偏移。R11三项CI均成功也未覆盖这项原生布局问题，旧R10没有动态重放，不将缺陷首次引入归因于R11。

最终仅共用minuteTooltipStyle设置transitionDuration:0及两项概览/回放回归，共2份前端文件，72源中70份保持。它取消提示层CSS显隐/位置过渡，隐藏宿主使用display:none，再次显示恢复block并用当前视口定位；不意味着hideDelay等所有计时器均归零。没有全页overflow裁切、修改图表数据/抽样/分母、依赖、resize或卸载逻辑。第一候选仅displayTransition:false，虽消除隐藏溢出，但再次显示/可见缩屏仍短暂749/590px，已保留中间证据，未当作最终验收。

原版两项宿主隐藏/恢复回归实际2失败、14排除；最终定向32项/4文件通过。W0最终共享537项/29文件、0失败/跳过，实际Python字节桥520.1822ms；maxWorkers=2、silent=false，Vitest18.22秒/命令18.9746403秒。类型、契约和显式mock build --manifest通过，72源起止相同，目标Vue/额外属性告警0。W3的同套537与本机结果分别留痕，不累计为更大的通过数。

最终共享源码的W3原生浏览器复验：桌面End→Escape→390×844，概览与回放页宽均375px，隐藏宿主0×0；手机再显示、概览提示可见时缩屏也保持375。375是390视口扣除经典纵滚动条，不是修改系统缩放。概览23:59原183条、未报警；回放00:03原10条/0.25/阈值1未报警，左移00:02原30条/1.5/阈值1已报警；点按仍只预览，不选详情。W0查看3张最终保存原图，独立呈现/源码核对另存；没有冒称root重跑浏览器、物理触屏或真实滚轮缩放。图例与密度状态按既有ECharts公共API回归覆盖，实际密度标签定位失败后重读DOM成功，未计为产品失败。

最终mock构建18文件，入口闭包319623、首页839780、全部JS936471字节；Node24.18.0 gzipSync level6逐文件合计103011/280069/314574字节，仅静态计量。大chunk513728字节及原提示保留，完整许可27705字节源/dist相同，依赖/锁不变。本地清单身份d0d482f5b0272e1a0cfe9981a40d14f84ab41e1f889b85a6543ab2fc5c3489c2，非官方校验或构建证明。

旧R11的18原字节、清单及发布身份保留为旧版，最终取包资格已撤回；W2等待本次实际发布SHA与新18文件清单，不使用旧包改名。Desktop、新CI及W2新备份验收待实际回执，不为回填自身哈希再发空提交；Data Gate BLOCKED、D1—D6、生产134/268与候选13/26及真实研究NOT_RUN保持。

## R11：默认示意视口适配与概览光感

R11由Desktop提交推送[4451024](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/commit/4451024b54abb02da9341c14351ea7529c144818)，精确14文件及官方/本地/跟踪同SHA，远端README与指南字节核对通过。首次[合成](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52203171890)、[契约](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52203171790)、[发布](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52203171831)CI均completed/success：前端535项/29文件、21.79秒、实际字节桥1672ms，CI未显式限worker；Python8207通过/91跳过/1警告/384子项、393.65秒；契约21/.70秒，维护13/.813秒、995文件0问题。npm ci摘要5 moderate及既有提示保持。

W1另外在原四项人工读数入口4/4通过后，复现桌面1366×768的End预览→Escape隐藏→改390×844视口，SVG已缩小而隐藏tooltip仍保留803px偏移，document.scrollWidth为1077px。冷手机刷新不复现，旧R10尚未动态重放，不能认定本轮首次引入；这项原生布局反例不能被单测/CI成功覆盖。旧18产物按原身份保留，最终取包通知已撤回，待独立R11b修复与新构建清单；不改R11提交或替换其失败证据。

W3明确迁回7份前端，W0核72份源码，其中65份与R10保持；6份代码、样式及回归与已审候选一致。README按LF规范化核原内容前缀保持，不把CRLF磁盘字节声称为原样不变。新增overview-layout.css仅含本轮样式，没有依赖、后端、契约或数据适配变更。

默认独立示意采用视口高度与间距规则，内容自然撑开，操作区底部保留间距，不固定整页高度、不隐藏任务或裁剪正文。概览工具栏合并UTC日期、任务编号、抽样提示和原生详情预览；这部分并非仅限示意。分析页保持原工具结构和R10a条件属性。曲线线宽、字号、颜色层次与桌面弧光调整不增加动画循环或素材，不改绘图保真、0/null、报警、原分钟分母及评价。

W3浏览器候选的六份运行源码已绑定共享身份：1586×992、1536×864、1440×900、1366×768、1280×720的CSS视口中，第三行底部均留27—43像素；390×844自然纵向滚动，任务表可局部横滚；683×384展开态通过内部滚动访问控件。683窄视口是CSS重排，不是已实测浏览器200%缩放。截图位图尺寸与视口/文件名不同，动效阶段未同步，不能据此作像素级性能比较。W0查看3张原图，独立审阅查看9张并核26张元信息；未重做浏览器。物理触屏、屏幕阅读器、投影、弱机及真正200%缩放仍NOT_RUN。

先写回归得到1失败/13通过，定向35项/3文件通过；私人全套534通过和单独排除的1项字节桥不相加为共享通过。W0最终共享实际535项/29文件、0失败/0跳过，包含Python字节桥516.3199ms；maxWorkers=2、silent=false，Vitest17.43秒/命令18.2253499秒。类型、契约与显式mock build --manifest退出0，72份源码起止摘要一致，目标Vue/额外属性告警计数均0。构建既有大chunk提示保留，不扩大为所有告警消失。

本次mock构建18份：主JS255802字节、入口闭包319623、首页闭包839759、全部JS936450；Node24.18.0 gzipSync level6逐文件合计入口103008、首页280055、全部314567字节，不是网络性能实测。最大共享块513728字节，Vite显示513.72KB。R8包、锁及27705字节完整许可保持，许可源与dist相同。逐文件本地清单SHA-256为230b8240dd342a61babdad2c4a464dc89da14a4ddf9149d57a8244ab4fc7d011，只标识此次产物，不是官方校验或构建证明。

最终dist等待实际发布提交绑定后交W2独立取用；没有把R15/R16旧包演练改称R11最终包、冷恢复或异机通过。此处为本批发布前快照，实际提交/三CI与新增布局反例见本节开头。Data Gate BLOCKED、D1—D6、生产134/268与候选13/26的身份边界，以及真实拟合/训练/评分/Q99和正式实验NOT_RUN保持。

## R10：原分钟预览、绘图保真与备用入口

R10与R10a已由Desktop发布[9078d3b](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/commit/9078d3b3b2f373a8fd398c4bb0cab7f640ef4ab6)，精确21文件及本地/远端/跟踪同SHA；main未合并。首次[合成CI](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52198843880)、[契约CI](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52198843869)、[发布CI](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52198843848)均成功。前端533项/29文件、22.06秒、实际字节桥1368ms，CI未显式限制worker；Python8207通过/91跳过/1警告/384子项、533.24秒；契约21项/.60秒，维护13项/.702秒、994文件0问题。npm ci摘要5 moderate和既有大chunk等提示保留，不借CI声称新生产审计或研究有效。

主R10初轮已明确迁回14份前端，13份代码/样式/测试与当时已审候选一致，README保留原R9前31199字节，再修订本轮标题、用语及共享实测状态。当时W0逐项核71份共享源，除README文案外与W1独立快照一致；R10a最终两项覆盖及复验另列下文；57份原文件、R8包/公开锁/27705字节声明及两份旧材料保持。没有迁入私人包、脚本、截图或运行目录，不改HTTP v1、生产134/268与候选13/26身份。

### 图表与明确操作

提示框从原始当前页按UTC时间查值，用DOM textContent展示任务来源、完整日期、流记录数“条”、异常分数、阈值与服务原报警状态；不把橙色散点高度读成报警次数，不在前端按显示精度重判。独立24小时示意不显示模型分数/阈值，不提供任务详情。

悬停、点按和图表焦点下的左右/Home/End只做本地预览；显式按钮或允许详情的Enter才读分钟详情。概览定位携带runId和timestamp，异步加载/返回后再核运行、分钟与焦点世代。流量未知报警以可见按钮预览原分钟，不补0坐标；0、未提供、不可评分及预热原因分别保留。

任务概览1000点以内全量画；需要抽样时保留各通道桶内有限极值、报警、无效、null及真缺口两端，再插绘图null断点。密度是软目标，补缺口顶点不计原分钟分母。抽样时披露保留点数，原始分钟预览仍可读未绘记录；同points引用、同runId只改密度保留缩放和图例，跨任务/新点列不作该承诺。UTC日期/任务编号与原值精度可辨，完整评价未重算。

### 实际检查与保留问题

首轮W0共享完整530项/29文件、0跳过，包含实际Python字节桥（505.5654ms）；maxWorkers=2，Vitest17.48秒、命令18.1098435秒。typecheck、contracts:check及mock build --manifest退出0，71份源起止摘要相同。私人529通过+1桥跳过、16条红绿主路径及工具/旧焦点失败各留原记录，不相加为共享通过数量。

首轮日志保留70条Vue开发/测试属性透传警告：分析专用focus-timestamp/focus-run-id的key也以undefined传到其他片段视图。冻结前R10a仅修App条件对象绑定及既有chart-inspection回归；三页不再传这些key，analysis的定位身份逻辑保持。默认透传的console spy与真实LazyPanel属性断言先在原App得到3失败/5项筛选跳过，再以修复版21项/2文件定向通过；没有全局console过滤、warnHandler或依赖变化。

W0按最终两文件重新绑定71源并完整重跑：533项/29文件、0失败/0跳过，实际字节桥552.2751ms，显式maxWorkers=2、silent=false，Vitest18.76秒/命令19.5417349秒；两种目标Vue/额外属性文本告警计数均0。类型、契约和mock build --manifest通过，71源起止不变。原530/70记录保留，不叠加新通过数，也不把该类告警0扩大为构建或依赖没有其他提示。主批14项集合不变，R10a更新其中App与回归，69其他前端保持；W1原四项没有对新App/新回归再次执行，五个核心图表模块与其快照相同，新两项由独立源码及最终完整回归覆盖。R10a未另做原生浏览器或HTTP实测。

W1在主R10初轮相同71源的人工A/B独立4/4通过：未知流量报警按钮、501点原时刻尖峰、两轴25%—75%及隐藏阈值保持、传入高度777仍读原始分钟；真实ECharts SVG/jsdom不等于原生浏览器。W3另在内置浏览器实测桌面1366×768与390×844窄视口：示意384条/已报警、任务30条/1.5/1/已报警，点按/键盘预览不选详情、明确打开后聚焦；展开焦点与密度状态保持。W0看保存的四张原生截图并核源，未重做浏览器。截图早于图下提示句的纯文字精简，不能说截图与最终文件逐字节相同；物理触屏/屏幕阅读器/投影/弱机及新版完整HTTP仍NOT_RUN。

### 离线与备用演练按产物分列

[演示指南](../guides/traffic-observatory-demo.md)沿用现有脚本，明确build前mock、项目preview默认5173/继承代理/不重建，独立5189示例；备用目录用既有Vite CLI以包根为root和固定回环5198，不新增框架，不用file://。包根无项目配置时没有该项目proxy，不能与项目preview混写；既有Node/依赖为前提，预览不自动校验清单。

独立核对的历史17份静态产物共1008147字节，清单身份f9339e512b0fd307e720e2ba7d38923e73f0f15f07bcdd7b4847ea06828a9151。R15该冻结包指定首页→四分钟回放→报警详情在页面连接受限条件下可走，13次GET中浏览器12次、工具1次，0API请求；不认证系统断网、扩展或后续构建。R16同字节加README/SOURCE/MANIFEST成为20文件/19条哈希，现有Vite CLI的16份运行资源200且字节相同；前台Ctrl+C外层exit1原样保留，端口释放。CSP来自旧验收服务器响应头，不随文件复制；它是R9备用准备演练，不是R10最终包、跨机恢复或无Node交付。Python替代启动、离线冷安装、R10最终备用包/离线全流程仍NOT_RUN。

### 静态体积、来源与发布边界

当前mock构建18文件，主JS255756字节、入口静态闭包319577、首页闭包839107、全部JS935798。Node24.18.0 zlib gzipSync level6按文件相加分别为入口102995、首页279922、全部314431字节；不是网络实测或Vite显示压缩值。总JS比R9略增，不能用主JS单文件略降宣称整体性能改善。最大图表共享块现为MinuteInspector约513.16KB，原警告保留，未提高阈值；完整许可27705字节源/构建相同。

W3参考ECharts官方axisPointer、HTML tooltip、联动/缩放与ARIA文档，自行实现Vue/DOM预览及极值保留；没有复制示例资产、随机数据或新增依赖，沿用既有Apache-2.0声明。独立源码、最终共享身份、指南和R15/R16原始证据复核分列。上述为当时发布前快照，最终发布及准确CI见本节开头；Data Gate BLOCKED、D1–D6及真实拟合/训练/评分/Q99/研究实验NOT_RUN不变。

## R9：本地提交回执与后台任务分开记录

R9实际由Desktop提交推送[a5fc8e5](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/commit/a5fc8e55c89d2ff6bf63ca2a4411dce3d3ae0b3a)，17个冻结Git对象及official/local/tracking同SHA，R8三文件不变、两旧材料保留、main未合并。[合成](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52189170755)、[契约](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52189170723)、[发布](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52189170868)均首次成功：前端508/26、14.87秒、实际字节桥2036ms，CI命令没有显式worker限制；Python8207通过/91跳过/1警告/384子项、388.20秒；契约21/.70秒，维护13/.770秒、988文件0问题。npm ci摘要5moderate及既有警告保留，不当作另跑生产审计。下述本地与独立检查保留原执行范围，不与CI累加。

R8已由Desktop发布[ccf013e](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/commit/ccf013e4635db758660f2470a8dd60d7f3e26e29)，精确10文件Git对象及官方远端SHA/README/声明字节核对通过。[合成](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52185343752)、[契约](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52185343882)、[发布](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52185343875)三项准确CI成功：Python8207通过/91跳过/1警告/384子项（633.42秒）、前端472/23（10.95秒）及实际字节桥、契约21、维护13/983文件0问题。CI安装摘要为5 moderate，不能据此冒称另跑全树或生产审计；R8本机独立审计结果仍单列。

### 本次实现与恢复边界

W3已明确“已迁回共享”，在ccf基点只迁入10份前端：本地回执分类、HTTP/mock/store、任务页、样式、3份新增回归及README增量。9份代码/测试/样式与已审候选一致，README保留原前缀后合并新增记录；R8的package、公开锁及27705B声明、55份其他前端和旧两材料保持。

本地尝试记录sending/accepted/rejected/unknown/not_sent，独立于后台queued/running/succeeded/failed。发送前校验仍使用原四字段；仅202及完整RunAccepted记录可信编号；404/NOT_FOUND、409/RUN_BUSY、422/VALIDATION_ERROR必须状态/code/错误体配对才明确拒绝本次。网络、坏正文/Schema、状态错配、200加受理体或通用5xx均保留未知，不展示原始异常或猜编号。合法拒绝继续使用当前后台固定公开消息；没有据此认证任意第三方错误正文。

未知提示说明可能已创建、不能按本次提交找回编号，普通提交禁用；每次“仍新建一次（可能重复执行）”仅由显式点击发起新的POST。未知记录不会因后续409、旧任务查询或新B受理而消失。已知编号先保留再查，首个GET失败可用同ID恢复；旧查看任务、提交回执与受理列表分别显示。迟到回执保留在原尝试/来源，不自动抢走已明确查看的任务，旧finally不结束新等待。当前UI的场景切换和底层测试接缝setApi范围分开，不承诺全工作区跨来源恢复。

没有自动POST、相同参数去重、意图头、新后端端点或服务端幂等；不能找回丢失的ID，不能把再次新建称为恢复原任务。提示仅当前会话，跨刷新不保证保留。R6三类结果GET时限没有扩大为POST时限；停止追踪不取消后台任务。简短操作见[任务提交与恢复](../guides/submission-recovery.md)。这只落实此前前台回执私案的局部，H15/生产研究契约仍保持原边界。

### 分别记录的验证

W0核10份最终磁盘/LF摘要及R8三文件不变；在共享R8工具链完整复跑**508项/26文件、0跳过**，含原Python字节桥。命令显式限制2 workers，Vitest16.39秒/墙钟16.857秒；类型、契约和build --manifest通过，65份公开前端文件检查前后摘要相同。原472与新增36包含在508内，不累加私人507+1桥跳过或他人复跑次数。五类最小红绿与生命周期/HTTP补充回归分列，未将所有36项都称曾失败。

W2原版独立入口15项及额外待回执快速重复触发1项全过，测试模板、四字段及无额外意图头、60秒虚拟时钟保持；双击待回执只有一次POST。其实际运行关键依赖已为R8版本，但候选package/lock声明仍旧，因此此15+1不冒充完整锁定树或508重新回归。证据为jsdom App/store/createHttpApi与内存Response，后台任务数0；不证明服务端exactly-once、真实TCP断连或浏览器通过。完整请求次数与后端新任务次数不互相替代。

另收W1原生Windows定向13组：**89通过、2原skip、55 deselected、0失败**，只运行一次；10份测试及342份相关Python源码前后稳定，前端迁入未改它们。两个skip为临时目录无独立有效8.3名，其后的别名冲突断言仍未执行，不推广为所有卷都不支持。原私有观察器将同名参数跨文件合并误报83，原pytest/JUnit及按执行顺序核正为89/2；保留原错误汇总与核正收据，不将其当产品缺陷或重新跑89次。本组与Linux的8207/91各自保留，不能相加或把Linux的skip改判通过。涉及人工数值和模型状态声明，但没有真实数据、拟合或模型运行时。

W3私人Chrome入口受能力限制未创建页面、0业务HTTP请求，其浏览器项仍NOT_RUN。W2随后独立使用合规in-app浏览器、私人回环代理和人工fixture/FakeExecutor完成指定流程；冻结构建27份运行源码与R13及最终共享逐项一致，R8包/公开锁和实际版本匹配，不能只凭HEAD代表源码。W0直接核27个SHA及保存收据、查看桌面未知状态与手机焦点截图，未冒称重做浏览器或重跑审计脚本。

后端产生完整67B/202后，代理仅一次主动丢回执，浏览器显示unknown且不造失败任务/编号；切页返回后保留提示，普通提交禁用。两次显式操作间136.729秒没有自动POST，含记录展开、切页与手机键盘聚焦；“仍新建一次”按Enter后产生独立B。最终2次POST、两个相同配置/不同ID的SYNTHETIC_ONLY/succeeded任务，旧unknown仍在；再按已知B查询只有GET，POST仍2。A仅由私人诊断/SQLite看到，从未输入浏览器，不代表产品恢复了未知编号。

390×844 CSS视口下文案/风险按钮可读、键盘焦点可见，document/body宽390；不是物理手机/触屏测试。首次私人代理额外CSP拦Ajv动态编译造成空白页，0POST/0任务，单列装置失败；另建尝试仅修私人响应头以允许既有行为，未改产品或浏览器设置，不认证禁止动态编译的CSP部署。两个有限门控均及时释放，无120秒超时；独立输出配置与数据库保存一致，后台正常退出、锁复取/私有进程与端口清理通过，原5173保持。当前测试来源控制台无条目，不推广为整个浏览器无消息。

这组浏览器/TCP验收只覆盖指定合成流程，不等于正式真实数据联调、服务端幂等或完整错误/导出/崩溃矩阵；409/422/坏正文完整矩阵仍只在R13离线回放验证，本组未重复。独立只读复核无业务阻断。私人首次异步化破坏发送前同步校验的回归已恢复；6项导入超时通过限制worker复跑解决，未提高用例timeout/产品阈值；类型、引号与GBK读取工具错误原样留证。

同一Node level6静态算法下：主JS255.902KB，入口318.494KB、首页828.807KB、全部923.575KB，gzip和102.545/275.226/308.969KB；原508KB图表提示保留。这不是网络或硬件性能重测；R8完整声明源/构建27705B原字节仍一致，没有新依赖或资产。

本批独立源码、证据和操作说明复核均无必须修复项；W0维护13项（1.781秒）、1007文件隐私/作者0问题、进度/差异、当前7份Markdown的709个本地链接及18个新增Wiki目标通过，知识页原YAML/旧正文/模式保留。Desktop发布/准确新CI尚待实际回执，不借用R8 CI。旧两文件和后续工作不纳入，main不合并。S2/Data Gate BLOCKED、D1–D6、134/268生产与13/26候选、真实训练/评分/Q99及正式实验NOT_RUN保持。

## R8：兼容范围内修复依赖，按最新R7源重新验证

R7已由Desktop发布[bce6edd](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/commit/bce6edd24d5669549133fb9a0701a60fb8e7b86d)，精确23文件与冻结Git对象一致，本地/跟踪/官方远端SHA相同，远端README字节等提交。[合成](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52182829205)、[契约](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52182829204)、[发布](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52182829197)三项准确CI成功：Python8207通过/91跳过/1警告/384子项（382.65秒），前端472/23（10.91秒）、契约21、维护13/983文件0问题。R7安装仍报告旧8审计节点，不能把本R8修复前移到它。

### 选择、实际锁与剩余命中

先在705d/R6固定源的隔离副本做Node空缓存冷安装、447项及官方来源/独立边界核查，获准后才把两份准确package/lock迁到已发布R7源；没有迁入导出源码、Python联接或后续W3副本。根声明仅Vite8.3.5→8.3.7；锁中parse5 8.0.1→8.1.1、semver7.8.5→7.8.6、glob13.0.6→13.0.7均在既有父范围内。选择依据为[Vite](https://github.com/advisories/GHSA-p4f5-76q4-ffq7)、[parse5](https://github.com/advisories/GHSA-wp8c-jm64-5g84)、[semver](https://github.com/advisories/GHSA-rfgr-cjwv-66j6)及[glob abort](https://github.com/advisories/GHSA-3g3m-2fjr-6pw4)公告的修复范围，不照audit建议强制升级或降级。

实际锁改变根记录及34个包节点。Vite新范围带动PostCSS8.5.35/Rolldown1.2.19及后代，parse5正式要求内层entities9；Vue侧entities7保持。16个平台binding按所选Rolldown精确声明锁定，新增WASM后备链是上游依赖，不是项目新增直接功能。生产根声明不变，但经Vue编译器生产可达的PostCSS8.5.31→8.5.35和source-map-js1.2.2→1.3.0确实更新；不能写“生产图未变”或“全部仅dev”。34变化节点的官方registry tarball/SRI、受影响范围/peer/引擎均核对，本轮未自行验证签名/attestation或其他平台运行。

最新共享全audit实际**退出1，5 moderate、0 high/critical**；`--omit=dev`退出0、报告0。残余为glob-ignore及minimatch两条不同公告，经test-utils/js-beautify/editorconfig/glob/minimatch传播计5个包节点，不是5个独立漏洞。现父范围不接受glob14/minimatch11，未force/override，不为清零改变父约束。版本命中消除不是实例触发或整体安全认证；glob弃用、Actions Node迁移、punycode/url.parse及原Python依赖警告分列保留。

### 最新源码实测与服务恢复

仅在项目环境执行按锁npm ci，复用此前已验证缓存，**不称共享安装也是冷缓存**；退出0，新增166个本平台包。Node24.18.0/npm11.16.0，安装时两份文件保持已审值；发布前只对glob.deprecated提示中的邮箱作必要脱敏，版本/下载地址/完整性与依赖图不变。W0在R7+新依赖完整复跑**472项/23文件、0跳过，含原Python字节桥**（Vitest9.88秒，命令10.440秒）；类型、契约、build --manifest、npm ls全部成功，61份公开前端文件在此轮检查前后不变。旧隔离源447与共享472分开，不叠加数量。

已核5173监听仅回环、命令行确属本项目Vite及原mock模式，停止该进程后安装，再以隐藏后台进程恢复127.0.0.1:5173和相同mock模式；首页、HMR客户端及实际store模块三GET均200，完整检查后仍保持可用。没有关闭他人服务或改变系统代理/浏览器偏好。此为进程/HTTP可用性，不是重做浏览器页面、真实模型接口或部署验收。

同一Node level6静态算法下，主JS254.538KB；入口317.130KB、首页827.443KB、全部JS919.068KB，对应gzip和102.035/274.716/307.473KB。新增独立Rolldown runtime helper随实际构建分发，旧508KB图表提示保留；这些小幅体积变化不代表网络/帧率性能改善。

### 许可与发布边界

实际构建911B的Rolldown runtime由入口和图表直接导入。已按精确安装版本追加Rolldown完整LICENSE及THIRD-PARTY-LICENSE（含Rollup/Evan Wallace两份MIT），并补Vite核心完整MIT；后者的preload在R7旧构建已存在，属于既有声明补足，不称R8首次引入。原8段22445B完整保留为精确前缀，新增3个来源段/4份MIT全文5260B，共27705B，见[分发声明](../../src/frontend/public/third-party-notices.txt)。再次build通过，16个非notice构建文件字节不变，source/dist声明原字节相同，本机HTTP也返回同27705B；仅声明文字变化不重复472项业务测试。开发依赖身份不免除实际生成代码的许可条件，也未机械追加全部开发工具依赖。

首次仓库检查因新锁的上游弃用提示含联系方式而失败1项。保持检查器和hook不变，仅把packages.node_modules/glob.deprecated里的邮箱替为显式省略标记，弃用/漏洞与付费支持提示仍在；其余JSON深等，npm ci --dry-run退出0、安装树前后不变。原安装锁SHA为6e4a2b74…da39f99，最终公开锁为88debf9638cdb75b386ad4c738c53eece0e48851cdc51601331fcb427560ec0e，不冒称原字节仍相同。随后1002文件隐私/作者0问题；维护13项、进度/差异通过，失败与修复分别留证。纯非执行元数据及许可文字未触发重复业务全测。

本批只涉及依赖清单/锁、必要许可声明和维护记录；HTTP Schema、公共研究契约、R7业务源与后续W3工作不混入。Desktop本批提交/推送及准确CI待实际执行，旧两份未跟踪保留，main未合并。S2/Data Gate BLOCKED、D1–D6、134/268生产与13/26候选、受理未知/H15私案和真实研究NOT_RUN保持。

## R7：四内页信息层级与展示语义

R6已由Desktop发布[705d28d](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/commit/705d28dc80856d485b727dad8828b7b163f24db5)，[合成集成](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52176057379)、[契约](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52176057461)、[发布检查](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52176057387)三项准确CI成功。Python8207通过/91跳过/1警告/384子项（544.88秒）、前端447/20、契约21、维护13/978文件0问题分列，不能充作R7结果。

### 诊断、修复与身份

W1在705d快照的人工诊断最终7项为2通过/5失败，对应四类问题；最初runner别名配置错误造成0执行，以及F1错误期望（50%应为57.1%）另列，不能算产品失败或重复加总。

- 换不同任务时，分钟/报警页分别回到第一页，保留起止与page_size；同任务重查保留页码。total>0而items为空明确为当前页空，提供返回第一页，不将其误说为范围无记录或无报警。
- 不可评价保留服务reason和背景人口；仅明确No labels才解释为缺标签。已知仅背景标签的No aligned normal/primary-attack labels不改写为缺失，不补造片段或0指标。
- HTTP的status、series、alarms、evaluation、minute核请求与正文run_id；公开注入适配器的消费侧也核身份。三读逐项返回时先核，首个错ID立即结束本批并取消其余等待。Schema合法不代表可以拼到另一任务；这只是受控错发响应的防线，不是后台实际错发证据。
- compare绑定适配器实例及世代，每次await后核仍有效；同对象setApi也换代。旧status不继续发评价，旧成功、错误和未完成状态不回填；普通活动任务切换仍允许合法比较完成。提交受理未知的私人设计没有借此实现，不增加自动POST重试。

顶部评价、混淆计数和coverage跟随**显式所选评价任务**，行内保留各run/evaluation身份。添加另一任务不自动切活动任务或评价主体；选择另一主体后，导出仍明确标活动任务编号。刷新当前评价优先新响应，读取失败不静默回退到旧比较缓存。FPR分母为FP+TN，不是normal coverage.total；片段长度不是FN。曲线、分钟表和报警可以筛选，评价及评价片段仍用完整任务。原始0/null、valid=true但alarm=null的未提供状态及不可计算原因保留，不自动排名或认证共同分钟/配置相同。

### 迁回及实际验证

W3已明确“已迁回交接”：16份前端仅含既有四页/App、样式、API/store守卫、README与测试；15份代码/样式/测试等于冻结私人候选，README另外记录实际共享验收。45份未修改起点仍相同，依赖/锁/公共HTTP Schema未改。新增25项纳入原447，既有路由探针修正了自身错配的受控响应run_id，未放宽URL/查询断言、共享fixture或Schema。

共享由W0完整复跑**472项/23文件通过，0跳过**（Vitest9.14秒，命令墙钟9.620秒），包含原Python字节桥；类型、契约和build --manifest通过，61份公开前端源码/配置检查前后摘要一致。私人471通过+1桥跳过另列，不能把跳过说成通过。选择评价、空态、分页、错ID和迟到比较等红绿记录与补充回归分别保留，不声称每项都曾失败。独立源码语义/来源审阅无必须修复项。W1另从实际共享61文件冻结快照，以相同最终入口/输入复验7项全部通过（旧基线同入口2通过/5失败），W0核当前61项仍等于其实际执行身份。范围是jsdom组件/store/适配器及受控响应，不是浏览器或真实TCP；7项不另叠加为472的一部分。

W3浏览器实查绑定对应私人源码，迁回后逐项身份及构建一致衔接，W0另查看最终截图，没有冒称重做浏览器全过程。1366×768与390×844 CSS视口的原生内容宽高另记，不放大截图冒充同尺寸；分析卡由约y458移至y322，双图高度仍340px，对比首行底约725px。手机外页不横溢，宽比较表局部横滚，键盘导航/筛选/定位及评价选择实查；这些不是首次用户用时、物理投影或弱机性能认证。R7真实多任务HTTP/错ID的真实TCP注入仍NOT_RUN。W1取源首次因fixture仅CRLF差异被拒及一次快照尚不存在的ENOENT均为0测试准备错误；修正只登记原字节/LF身份，未改变共享fixture、输入字段或验收断言，不当产品缺陷或研究Gate放宽。

静态构建主JS254.416KB；入口静态依赖闭包317.099KB、首页含趋势827.466KB、全部JS919.060KB，对应Node level6逐文件gzip和为101.846/274.567/307.310KB。内页主体样式按需加载，原508KB图表提示保留，不改阈值；这些数值不是网络耗时或帧率重测。原8份完整许可声明与构建副本22445字节一致。

### 设计来源与保留边界

参考[Grafana Stat](https://grafana.com/docs/grafana/latest/visualizations/panels-visualizations/visualizations/stat/)的单值层级及[Tremor KPI](https://blocks.tremor.so/blocks/kpi-cards)、[筛选](https://blocks.tremor.so/blocks/filterbar)、[空态](https://blocks.tremor.so/blocks/empty-states)的信息组织，自行实现Vue/CSS，没有引入其组件、代码、截图、资产或新依赖。Grafana[默认许可证为AGPL-3.0-only且有目录例外](https://github.com/grafana/grafana/blob/main/LICENSING.md)，Tremor Blocks[为MIT](https://blocks.tremor.so/license)；原则参考不冒称复制实现。实际增量审阅未见移植，无需新增分发声明，原声明全文保留。

本批界面仍用原共享依赖。现有锁审计8包节点（6 moderate/1 high/1 critical，含传递影响）留痕，私人修复候选另批处理；版本命中不等于已核实例触发或安全已认证。W0维护13项、1001文件隐私/作者0问题、进度/差异与705个本地链接通过；18个新增Wiki目标存在，原YAML/历史和只读模式保留。Desktop发布/本次准确CI未运行便不填成功；两份旧材料、私人依赖副本及后续工作不纳入。受理未知/H15仍为私案；S2/Data Gate BLOCKED、D1–D6、134/268生产与13/26候选、真实研究NOT_RUN保持。操作见[三分钟指南](../guides/traffic-observatory-demo.md)。

## R6：限定结果读取预算，并在旧批次结束时取消传输

R5已由Desktop发布[c405441](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/commit/c4054418a2f998d6f7d839858eaad0461416a445)，[合成集成](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52172184473)、[契约](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52172184495)、[发布检查](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52172184499)三项准确CI成功。Python8207通过、91跳过、1警告、384子项（403.57秒）；前端431/18、契约21、维护13/976文件0问题分别记录，不充作R6结果。

### 实现范围及先失败检查

仅series、alarms、evaluation三读新增30000ms异步等待总预算，由fetch发起覆盖到JSON正文完成；比较页的evaluation也适用。计时器不能抢占同步解码/校验或主线程阻塞，后台调度可能延后；不把它写成严格服务SLA。status、minute、datasets、POST和导出均未增加该时限，模块加载原15秒保护也不是HTTP时限。

每批结果共用AbortController；新世代先使旧结果失效，再取消旧传输。首错取消同批其余读取，旧finally只释放自己的引用，现有世代守卫继续抑制迟到成功、失败与清理。clearResults、换任务/适配器及App卸载清理等待；离开分析页本身不等于卸载App。取消只结束本地读取，不取消后台检测任务，也不自动重提POST。

七份前端已明确迁回，最终摘要全部匹配；W2独立冻结的49份候选文件也与共享文件一致。W0完整复跑**447项/20文件通过、12.55秒**（原431加16），类型、契约及build --manifest通过，包含Python字节桥，无跳过。私人副本的446通过/1桥接跳过与共享结果分列。正文挂起、两路fetch、父取消、首错及清理等按交接逐步RED→GREEN，其余补充回归不冒称都曾失败。无后端、公共HTTP Schema、锁文件或研究协议变更。

本次静态构建主JS253.753KB；入口依赖闭包316.436KB、首页含趋势826.803KB、总JS913.481KB，对应Node level6逐文件gzip估算为101.648/274.369/305.644KB。它们不是网络性能重测；508KB共享图表提示保留。原8份完整声明与构建副本22445字节一致，无新增依赖或资产。

### 真实传输的有限证据

W3使用浏览器→独立同源故障代理→原后端FakeExecutor，业务仍为统一四分钟/134维SYNTHETIC_ONLY。一次人工受理后，浏览器故障核查仅GET，代理内POST为0；最初人工路径/代理配置失败未形成任务，修正后成功，不归因产品重试。alarms部分正文挂起约30012ms后连接关闭，固定提示“结果读取超时，请重试读取。”；同run手动恢复4/3/1。首错取消同时挂起的siblings、同编号替代旧批及空范围完整评价保持另有对应记录；旧自然中断根因仍未知，主动故障不能作为其溯因。

W2另在Node真实Vue/Pinia store、native fetch及TCP中独立核四项，不冒称浏览器验收：等待头/部分正文的旧请求分别在替代动作后约3.3022/2.6407ms关闭；无替代动作的两次deadline调用分别约30004.4116/30009.1838ms结束，连接随后关闭。35000ms私人安全释放未触发，四条故障均无released事件，不靠代理到时放行获得通过。之后同run重读均成功且三项运行身份一致；后端正常退出、端口重绑、同库锁复取及挂起响应清理均通过。W0核保存收据与源码身份，未另跑这些TCP或浏览器流程。

这两组不是全API、后台计时精度或完整HTTP业务矩阵。W2单挂alarms的四项与W3浏览器多请求故障分开；App卸载的真实wire、分钟详情、导出/活动轮询取消及自然中断根因仍未认证。原完整评价、0/null、标签与任务身份规则不变，恢复操作见[演示指南](../guides/traffic-observatory-demo.md)。

本批只整合七份前端与必要维护记录；研究线索仅归入本机既有知识记录，区分后续指定正文局部与个人全文精读，不公开私人笔记。排除后续R7业务改动及两旧材料，不合并main。D1–D6、134/268生产与13/26候选身份、S2/Data Gate BLOCKED及真实模型/正式比较NOT_RUN保持。

## R5：球面粒子、生命周期、双污染并集与R4源码HTTP复核

R4已由Desktop发布[ea60be8](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/commit/ea60be846b7652e0cf455d973a2820d1ea1ad2bb)，[合成集成](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52164232819)、[契约](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52164232787)、[文档](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52164232792)三项准确CI成功。Python8206通过、91跳过、1警告、384子项（628.62秒），前端421/17、契约21、维护13/975文件0问题分列；不是本批新结果。

### 验证供给的精简回归

[既有测试文件](../../tests/data_audit/test_validation_supply.py)保留40个单点用例，仅新增双污染并集一例。人工验证段局部6无效，H30共同端点37、38、39的窗口分别为[7,37]、[8,38]、[9,39]；Attempted位于7、8，排除窗口的并集只有前两个。P_U/P_A整窗正常剩1、P_B剩3，而三政策当前正常/攻击/未知仍为3/0/0，缺项仅test_attack。重复扣减会错算为0，私人变异红例可检出这种指定错误，不表示当前产品发现新缺陷。

W0核迁回两文件身份并实际复跑**41项通过、8.70秒**。原40包含在41内，私人与共享复跑不相加；不修改业务逻辑、发布v1当前标签计数或研究参数。[人工输入对齐记录](../research/2026-12-21-candidate-alignment.md)仅将旧后续事项链接到已有验证供给复核，协议仍待冻结。

### HTTP复核绑定的版本与有限结果

W2本轮真实localhost TCP与浏览器使用R4源码：28个运行文件起止映射SHA均为32343006096a828eebba22ceed2878198f409e6878dd7bacde8041ae7911bcdb、无中途变化。W0再核28个原始文件摘要及归一化Git blob均等ea60be8；不能只凭开始时的HEAD推断实际源码。仍为统一四分钟/134维手写fixture及FakeExecutor，无核心模型执行。

本组观察到HTTP不显示mock直达入口、API日志未见synthetic-succeeded请求；空范围与范围外片段详情保持各自来源；当前范围报警/上一条值与GET一致。一轮模块503后重试恢复同一任务，旧模块迟到不抢回页面。有效跨任务试验中，A的00:02保持约13.863秒，先选B的00:01再人工释放A；之后仍为B的运行身份、分钟值及详情焦点。这是指定时序的有限验收，不概括所有竞态或加载故障。

**连接异常保留。** 第一轮私人30秒门控到期，B结果读取出现一次连接错误，没有完成预定的B分钟选择，不能算有效竞争通过。日志有series/evaluation 200但缺配对alarms记录，根因未确认；独立GET正常，同B重新读取恢复2/2/1，后续有效试验未再复现。私人门控上限调整不构成产品修复，最终重载console空数组也不代表整轮无错误。

W2还指出HTTP未选任务时的分析文案仍提载入合成样例，本批前端已分模式修订并新增回归；不能把旧文案扩大为mock数据进入HTTP。两新测试服务与标签已关闭、同库锁可重获，原服务不变。三导出完整矩阵、后续R5新前端完整HTTP未在本组重跑。W0仅读保存收据，没有重新操作浏览器。

### 明确迁回后的前端与来源核对

W3已明确“前端已迁回交接”，七份最终文件摘要全部匹配。球面采用局部薄亮弧和向下衰减的暗面，前景飘带与散点沿用Canvas2D；这些装饰不表示真实地理或流量。尺寸变化时重建有界粒子缓存，保留30Hz上限和最高1.5 DPR。减弱动态、后台与离屏暂停；卸载取消连续与尺寸回调、销毁球体、移除监听及缓存，迟到回调由alive守卫拒绝。WebGL后备保留2D，两者皆不可用时不空跑，零宽容器恢复后可启动。

W0已在共享源码实跑**431项/18文件通过、11.79秒**，类型、构建及契约检查通过；检查期间50份源码/配置摘要未变，最终交接再次核得相同源码身份。原421项包含在431内；新增9项生命周期及1项HTTP文案回归，原5项球体断言保留。最初8项生命周期对旧源码有3项失败，另1项后补；HTTP文案先失败再修复，不写成全部9项最初都跑过RED。维护13项通过（2.041秒），993文件隐私/作者检查0问题，进度与差异检查通过。

W3对三组视口做同初始相位的前后截图，另外实查普通动态/暂停、切页、手机滚动、搜索焦点及四分钟定位；动态与暂停图像只用于有限差异分析，不当FPS或逐像素完全静止证明。无WebGL是私人故障注入，不能替代真实GPU故障。新版HTTP初始文案只在没有后端的前端模式下检查，初始化连接拒绝属该条件的已知结果，不称完整HTTP业务复验。W0未另跑浏览器；弱机、真实投影、屏幕阅读器及最终R5完整HTTP仍NOT_RUN。

主JS253.466KB、入口静态闭包316.149KB、首页含趋势826.516KB、总JS913.194KB；入口静态闭包、首页含趋势和总JS的Node同一level6方法逐文件gzip估算分别为101.548、274.269、305.546KB，不是实际传输量或性能结果。508KB共享图表提示保留，未调高阈值。

来源参考：[three-globe球面层](https://github.com/vasturiano/three-globe/blob/master/src/layers/globe.js)、[大气层实现](https://github.com/vasturiano/three-globe/blob/master/src/utils/GlowMesh.js)及其[MIT许可](https://github.com/vasturiano/three-globe/blob/master/LICENSE)，以及[Three.js官方粒子波浪源码](https://github.com/mrdoob/three.js/blob/master/examples/webgl_points_waves.html)及[MIT许可](https://github.com/mrdoob/three.js/blob/master/LICENSE)。上游波浪的位置与点大小使用同正弦联动，本项目自行加入运动与高光错相；两者已在前端说明中纠正区分。只取视觉原则，未复制代码、shader、纹理或资产，也未加入Three.js或新依赖。最终diff与许可独立核对，原8份完整声明保持，源与构建副本22445字节逐字节一致。

本批仅按R5清单准备Desktop发布和准确新CI，排除R6、私人产物及两份旧文件。D1–D6、Data Gate BLOCKED、134/268生产与13/26候选身份保持，真实模型和正式研究仍NOT_RUN。

## R4：明确演示路径、进程回归与来源边界

R3已发布[fc631b7](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/commit/fc631b77eb5aef30bcad4614464cf3f4415126b9)，[合成集成](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52160660860)、[契约](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52160660797)、[文档](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52160660849)三项成功。远端Python8206通过、91跳过、1警告、384子项（649.29秒），前端403/15、契约21、维护13分别通过；本批新CI另核，不沿用。

### 工程实现与实际检查

W2只扩展原[test_process.py](../../tests/backend/test_process.py)，没有新增服务框架。原用例已有真实loopback，新增三下载原始头/字节/manifest、同运行身份、两种409、安全404/422/405/500、真实崩溃和两终态跨重启保持。每阶段有界回收Popen，再重绑端口并监听、重获同库锁，各限2秒；不把资源可用写成所有后代PID的形式化认证。W0从共享入口复跑1个进程用例及33相邻检查，**34通过、1既有警告，5.96秒**；私人36项包含两个有效性反例，不累加或冒充已提交测试。

W3核起点后迁回十份前端文件。首页“四分钟样例”只在mock显示，store另有HTTP守卫；重置范围/分页但保留核查场景，不把failed改成功。报警分钟、未报警片段及当前页上一/下一条使用各自保存来源，保持原报警状态、null与真实0，过期响应不能抢焦点。搜索、趋势、手机抽屉处理进入、Tab圈定、Esc及返回焦点。两图表把观察器尺寸更新合并到下一帧，已有实例只resize，卸载取消回调；不改数据或完整评价。

十份最终前端身份已核一致；W0独立完整**421项/17文件通过，9.78秒**，typecheck、build --manifest、contracts:check通过。源/构建第三方声明仍逐字节一致，无依赖或契约变更。主JS文件251.93KB，静态入口闭包实际314.613KB、首页含趋势824.980KB、总JS911.570KB；均为本次静态清单，不能把主文件当入口闭包或沿用旧网络性能结论。508KB共享图表提示保留。

W0维护13项通过（1.925秒），工作区992文件隐私/作者检查0问题；进度、差异及独立文档/来源边界审阅通过，214个本地链接存在。新CI待本批准确提交，不以这些维护检查代替研究验收。

W3在共享mock浏览器复核桌面/手机、键盘/嵌套关闭及七条尺寸观察，无横向溢出或新控制台错误。工具辅助批处理路线6次点击变4次、前后数秒记录受工具节奏影响；不是首次用户测试，也不是硬件/网络性能证据。W0没有另跑浏览器。新版完整HTTP业务未重跑，后端单进程回归与前端mock验收分列。[三分钟指南](../guides/traffic-observatory-demo.md)已按实际按钮同步。

### 研究证据的最小增量

仅向[既有生成版本记录](../research/2026-12-21-gate-source-review.md)补Java依赖/native路径区分及PR11日期，[方向记录](../research/2026-12-21-directional-inputs.md)仅交叉引用，未改条件推导。端口0不等于协议0成因；没有取得同一发行物到实际生成环境的绑定。候选13/26维与当前CLI/API/Vue使用的134/268生产契约分列；本轮人工HTTP是四分钟/134维样例。

本批不含R5。D1–D6、来源未绑定、时区及数据许可等未决限制按原记录保留，Data Gate仍BLOCKED。未访问真实载荷、下载数据、执行作者程序，真实拟合/训练/评分/Q99、正式比较和生产迁移均NOT_RUN。

## R3：按需加载与人工HTTP证据

R2已由Desktop发布[b6917c5](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/commit/b6917c5e8504b5360268d5da056607c74cee7d31)，[合成集成](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52157849912)、[契约](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52157849928)、[文档](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52157849940)全部成功。远端Python8206通过、91跳过、1警告、384子项，486.19秒；前端392/13、契约21、维护13分别通过，不与本地累加。旧24失败与隔离Linux缺torch的6个环境失败仍保留。

### 证据所对应的源码

W1只读整理精确期望，没有运行HTTP。W2在异步加载迁入前，使用R2前端、原create_app与人工FakeExecutor完成真实localhost TCP及浏览器验收；核心和后端在9207c6c至b6917c5无业务变化。成功任务为run-c4cec881efd1403db212a66b3f17aa44，统一四分钟fixture的SHA为48f577aab3ec4e43797a98bd164a62a73bb8c1a4674573c2abd54eaeb68ce319。最终阶段收据共45个HTTP请求，浏览器轮询和验证复跑不包含在45内。

已核202受理、门控409、同run_id五页、4/3/1、完整混淆0/1/1/1、正常覆盖2/2、攻击覆盖1/2、排除攻击1。半开范围、跨页与空范围正确，完整评价不随筛选重算。三类导出与同次manifest及保存文件字节相同：metrics743字节、config382字节、scores2109字节；浏览器在空筛选后仍下载完整4行。分数首行物理null；config正文和scores列不必包含run_id，运行身份由URL、下载名与manifest绑定。

人为异常的第二任务只返回安全EXECUTION_FAILED，不泄漏注入路径或堆栈；切换失败任务会清除旧结果。真实子进程重启保留两个终态及分数导出，未测试遗留running恢复。新测试端口15172/18212与浏览器标签已关闭，原服务未动。Windows Arrow转Python时间的环境问题只在私人校验脚本处理，未改业务或安装时区依赖。这些是人工工程验证，不是真实数据联调。

W2观察到“完成任务但筛选为空”的概览仍提示完成任务。R3a专门修文案；最终异步版本不沿用本次R2源码的完整HTTP通过结论，另按下述实际整合结果判断。

### 按需加载的收益与代价

W3先在独立副本实现，核48个起点文件身份后迁回；四内页、首页趋势和有结果的分析图按需导入，沿用导航/会话，不新增路由或依赖。LazyPanel提供中文加载、失败、15秒超时与重试；旧异步结果不能在切页后迟到挂载，原生import网络本身不可取消。

| JS范围 | 同R2基线KB / gzip估算KB | R3优化KB / gzip估算KB |
| --- | --- | --- |
| 入口静态依赖闭包 | 898.445 / 296.001 | 310.411 / 99.452 |
| 首页含趋势 | 898.445 / 296.001 | 820.652 / 272.116 |
| 全部页面 | 898.445 / 296.001 | 905.023 / 302.615 |

上表是W3同源对照，gzip为Node level6逐文件求和，不是Vite日志体积，也不是实际压缩传输量。入口减重约65%，首页全部JS约少8.7%；总JS反而多6578字节，不能称总包减少。首页实际5次JS请求；初访页面按需GET、空分析不取重图、再次进入数据页不新增JS；一次人为503后重试200并保留任务会话。两测量服务不压缩且no-store，未测FCP、下载速度或硬件性能。508KB共享ECharts警告保留。

### R3a修复与最终整合

筛选为空、空页、流量全null、未选择/运行/失败状态分别提示；空范围可回分析调整，空页只重置分页，真正流量0保留图表。W3先复现6项中5失败、1项原本通过，再修复6项通过；HTTP服务未重启。W3实际在原mock服务复核2027空范围及返回分析保留起点，不外推为最终版本完整HTTP复验。

九份前端文件已核对W3最终字节清单。W0独立复跑403项/15文件通过（10.33秒）、typecheck、build --manifest及contracts:check通过，原397项包含在403内。最终R3a构建入口静态闭包311.788KB、gzip估算99.910KB；首页含趋势822.029/272.574KB；总JS906.400/303.076KB。此为W0读取最终构建清单的静态计算，不是上表网络请求重测，也不能把249.10KB主文件单独当入口闭包。第三方声明源与构建副本仍逐字节一致。

W0仓库维护13项通过（2.204秒），工作区990文件隐私/作者检查0问题，进度与差异检查通过；独立文档审阅207个本地链接存在。维护检查不能替代产品浏览器、真实数据或研究验收。

新[三分钟演示](../guides/traffic-observatory-demo.md)主路径使用mock，明确JSON与Parquet边界；HTTP需先准备独立FakeExecutor。独立核查补齐了点行“详情”的操作，并把片段长度说明放回分析页；W0未重新执行整套三分钟浏览器流程。所有研究Gate、134/268契约、真实执行及最终协议保持原状态，本批不混后续R4。发布及新CI以准确提交另行核对。

## R2：固定身份、历史区间与界面收尾

首轮26文件已由Desktop发布为[9207c6c](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/commit/9207c6c0a0eba174dd6cc99eb4eb4b80ac96fa72)。[文档](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52152986303)与[契约](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52152986241)成功，[合成集成](https://github.com/QCYM-qcym/HITWH-Computer-Science-Department-of-Harbin-Institute-of-Technology/actions/runs/52152986249)前端成功、Python失败：24 failed、8150 passed、91 skipped、384 subtests passed，565.70秒。旧失败保留；后文首轮发布前记录作为历史，不代表当前远端状态。

- W1修复历史区间辅助校验：先核完整规范分钟轴与history整数，再逐连续段裁预热，拒绝重复、相邻假拆分、重叠和倒序。真实缺口仍重置。四份公开聚合输出保持原身份，没有发现或宣称旧人口误算。
- W2复现不同NumPy CPU派发改变82格变换值末位，现场重做人工预处理导致固定包身份变化，共同掩码不变。默认Linux可过，未核远端硬件，不能笼统归因为Linux。修复加载[原已登记人工准备包](../../tests/fixtures/fixed-demo-prepared-v1/README.md)，保留五身份/审核摘要、严格codec、raw配对、派生复核与1e-12容差，不刷新golden值。
- 准备包为5个JSON及README，含人工输入、标签与六个样本的保存预处理状态，无源数据或IF/AE权重。现有JSON/Markdown的LF属性足够；工作区与Git归一化blob、成员摘要和COMPLETE绑定一致。保存的人工状态不能写成真实拟合证据。
- W3补状态步骤图和内页层级，failed不推断所有步骤成功，混淆矩阵直接显示API原值。WebGL实际探测处理空实现/异常/丢失；隐藏或离屏停止调度，最多30Hz，修正DPR重复缩放。粒子上限8460降为4224；这是实现约束，不是硬件性能达标。

| 本轮实际执行方与范围 | 结果 |
| --- | --- |
| W0独立整合前端 | 392项/13文件，12.62秒；类型、构建、契约检查通过 |
| W0历史辅助及相关回归 | 83项和24个子项，4.70秒；含新29项 |
| W0独立前驱集合对照 | 690人工例；四份完整canonical聚合身份保持 |
| W0固定身份相关十文件 | 132项，21.61秒；此前两文件23项不累加 |
| W2隔离Linux禁派发 | 原失败四文件含新回归53项通过；完整相关126通过、6项因缺torch失败，交新CI验证，不删跳测试 |
| W1交叉审阅 | 固定身份、调用链与授权范围无阻断；只读审查不算模型执行 |
| W0仓库维护 | 13项通过，1.936秒；976文件隐私/作者检查0问题，进度和差异检查通过，保留换行提示 |
| W3实际浏览器 | 1366×768首屏任务完整，390宽五页无横向溢出；人工任务、分析/预热、比较、失败案例可操作；W0本轮未另跑浏览器 |

构建JS898.44KB、gzip298.47KB，仍有大于500KB提示，未称首屏拆包或加载性能达标。第三方声明构建副本与public原件22445字节一致，依赖及锁未改。W3参考[Linear设计说明](https://linear.app/now/behind-the-latest-design-refresh)及[Geist颜色](https://vercel.com/geist/colors)组织层级与中性表面，只借鉴原则，不复制品牌、字体或素材。COBE沿用已锁发行物；外部live/放大观察超时与本地验收分列。

本批不含后续R3。新版真实HTTP/CLI联调、冷安装、硬件性能及修复后远端CI未预先通过。Data Gate仍BLOCKED，真实数据访问、训练、评分、校准、正式实验均NOT_RUN；不改标签政策、分段、窗口、分位点或134/268生产契约。新发布按准确提交另行核对。

## 首轮设计与发布前记录（历史保留）

### 设计来源及落实范围

采用参考图的深色背景、浅色文字、细分隔线、青绿色曲线和橙色报警提示，保留侧栏与顶部工作区。概览上部使用自转COBE点阵地球与流动粒子，下方展示摘要、24小时合成趋势和近期任务。其余四页沿用同一套导航、间距、表格、空态和状态颜色。

图上的1,440、1,386、12和03为概念示例，不能直接当成后端统计。地球、粒子和装饰点位不表示真实采集地点、IP归属或网络连接。首版一次执行一个真实检测任务的限制不因概念图中的任务数量而改变。

| 页面 | 本轮实现目标 | 验收时核对 |
| --- | --- | --- |
| 概览 | 独立24小时合成示意、地球与粒子、摘要和任务入口 | 明示合成；曲线完整且来源独立；任务信息取现有记录，不混用示意数字 |
| 数据查看 | 统一登记信息、有效性与空态样式 | 保留原数据身份和选择行为，不接收任意服务器路径 |
| 检测任务 | 统一任务创建、状态和错误反馈 | 沿用方法及请求字段，单worker冲突与失败仍由后端决定 |
| 异常分析 | 统一ECharts曲线、报警和解释展示 | 无效/预热保留空值，缺通道不填0，分页不重算完整评价 |
| 实验对比 | 统一计数、指标、原因和导出入口 | 保留null及原因，不根据展示排序自动判优 |

24小时趋势单独构造合成示意，不扩展或插值既有短回放来冒充一天采集，也不影响任务分数、阈值、标签、导出或研究分母。示意量的单位由页面说明，不冒称真实带宽或真实检测结果。既有数据源钟面和HTTP契约时间语义分别保留；界面改版不认证UTC、调整时区或移动分钟。

## 开源复用与本项目工作

| 组件 | 已观察到的依赖声明 | 本次取舍及适配 |
| --- | --- | --- |
| COBE | cobe 2.2.1 | 直接调用地球绘制库；本项目负责Vue挂载、尺寸、动画和释放，以及不支持WebGL时的回退 |
| Lucide | @lucide/vue 1.96.0 | 使用统一线性图标；本项目提供中文标签、按钮名称和状态含义，不用图标替代可访问名称 |
| Apache ECharts | echarts 6.1.0，已有依赖 | 继续复用折线和散点等能力；本项目维护合成/保存结果的适配、空值、单位和选择行为 |

上述版本在本轮读取的声明、锁文件与本地安装包元数据中一致；安装和构建是否通过仍按W3实际记录判断。2026-12-28已核本地发行声明并对照官方版本：

- [COBE 2.2.1](https://github.com/shuding/cobe/blob/2.2.1/LICENSE)为MIT，分发时保留完整版权、许可与免责。
- [Lucide 1.96.0](https://github.com/lucide-icons/lucide/blob/1.96.0/LICENSE)随包既含ISC，也含指定Feather派生图标的MIT；保留完整文件及图标名单，不能只记为ISC。
- [ECharts 6.1.0](https://github.com/apache/echarts/blob/6.1.0/LICENSE)为Apache-2.0，并有[NOTICE](https://github.com/apache/echarts/blob/6.1.0/NOTICE)及[d3的BSD声明](https://github.com/apache/echarts/blob/6.1.0/licenses/LICENSE-d3)，对应文件须随适用分发保留。

已新增[前端第三方声明](../../src/frontend/public/third-party-notices.txt)，原样收录三项组件的许可，以及ECharts的NOTICE/d3声明、zrender 6.1.0的BSD许可和tslib 2.3.0两份声明，共8份原始文本。tslib声明是为完整留痕主动保留，不把0BSD写成强制署名条件。Lucide的既有Vue peer不在此次依赖树扩审范围。
W3收尾完成后，W0独立复跑构建并核对dist.local中的第三方声明与public原件逐字节一致：22445字节，8份原始文本全部保留。W0只新增获准的notice源文件，没有改动其他前端源码。本次不是完整前端依赖树审计，也不将代码许可当作地图、地理数据或流量数据许可。实现选择分别参考[COBE用法](https://github.com/shuding/cobe/blob/2.2.1/README.md)、[Lucide Vue接口](https://lucide.dev/guide/vue)和[ECharts按需引入](https://echarts.apache.org/handbook/en/basics/import/)。本轮不复制第三方产品页面或引入新的界面框架。概念图是用户认可的布局来源，组件实现和数据绑定由本项目完成。

地球动画、粒子和图表须在组件卸载时释放，尺寸变化不能重复叠加实例；减少动态效果偏好、窄屏、键盘操作及WebGL不可用均列入验收。程序性粒子不新增远端图片、字体或网络数据源。

## 分工和当前状态

| 工作 | 独占范围 | 当前状态 |
| --- | --- | --- |
| W0 | docs/project、根README、知识库记录；后续整合与唯一Desktop操作 | 本轮维护材料已建立，初次独立检查通过；最终整合待通知 |
| W1 | 数据口径核查 | 规划进程已交接口径审阅完成；待最终整合核对 |
| W2 | 接口核查 | 规划进程已交接18项人工fixture/FakeExecutor定向API测试通过，未训练 |
| W3 | src/frontend全部实现及其README | 最终交接完成；W0整合复跑387项前端测试、类型、构建和契约检查均通过 |
| 规划进程 | 读取各会话成果并通知整合 | 已在短轴修复后明确通知最终通过并授权Desktop发布 |

W1/W2以上状态来自规划进程交接摘要，W0没有将其记作自己独立重跑。18项定向API检查不能替代真实模型、完整HTTP/网页联调或研究效果验收。
Desktop最初显示其他文档工作树，选择操作两次被客户端拒绝。重新读取窗口并直接使用最新返回的state.window后已成功选中codex/candidate-flow-adapter；两份旧未跟踪材料已在Desktop取消纳入。不得从其他分支提交本批。当前尚未点击Commit，实际发布与新CI另记，不预填提交号。

保留已有未提交前端工作和两份旧未跟踪材料。本轮不改模型、后端、原始数据或公共契约。W0不提前暂存、提交或推送，也不通过CLI或API代替GitHub Desktop。

## 本次发现与最终验证范围

前一版本384项通过后，独立验收发现四分钟样例的X轴标签重复，曾暂停提交。W3修复并增加3项实际ECharts SVG回归；最终387项通过，四个刻度为00:00、00:01、00:02、00:03，合成样例仍为4分钟/3有效/1报警。两次测试范围不相加，原问题保留。

无任务的模拟首页展示1,440分钟/1,386有效/12报警及三条示意记录；打开会话任务后改用当前结果页和会话记录。HTTP模式没有任务时保持空态；未知flow_count不补波形，真实0值保留。24小时示意不进入store任务、HTTP、评价或导出。以上界面语义由W1/W2审阅、W3测试及整合检查分别支持。

W0实际执行：
~~~text
npm --prefix src/frontend test -- --run
npm --prefix src/frontend run typecheck
npm --prefix src/frontend run build
npm --prefix src/frontend run contracts:check
~~~

发布前再次执行仓库维护13项、进度及工作区966文件隐私/作者检查，均通过；保留换行提示。源分支仍为codex/candidate-flow-adapter，两份旧材料未修改并取消纳入。

构建仍提示入口chunk大于500KB（约895.35KB，gzip297.39KB），保留为优化项；未据本轮结果宣称性能指标达标。真实HTTP模型链、训练、GPU及正式比较未运行。Desktop最初的客户端错误已恢复，不删除早期失败回执。

## 验证记录

| 类别 | 本轮状态 | 说明 |
| --- | --- | --- |
| 基线、参考图、旧研究状态 | 已核对 | df11af00开发分支；概念图已看；S2仍BLOCKED |
| W0进度、维护测试、隐私、作者及差异 | 初次检查通过 | 进度一致；维护13项；初次960文件零隐私/作者问题；差异无空白错误，保留换行提示；定向36项、667个本地链接与22个新增Wiki链接通过。最终整合仍需重验 |
| 新前端测试、类型、构建、契约检查 | W0独立整合复跑通过 | 387项/12文件，9.92秒；Node24.18.0/npm11.16.0；类型、构建、契约检查均exit0 |
| 桌面、390px、动画及短轴 | 规划进程独立观察通过 | 两区域随时间变化；减弱动画后均静止；390px的scrollWidth=390；五页可切换；四分钟刻度及4/3/1已复核。W0未冒称自行浏览器验收 |
| 本批Desktop提交、推送、远端CI | NOT_RUN | 已获整合发布通知，等待实际执行；不得预填提交号 |
| 真实数据、模型和正式效果实验 | NOT_RUN | 本轮没有相应执行范围 |

概念图、代码、合成示例、维护检查和浏览器验收分别记录。界面或合成检查通过不会增加研究验收计数；Data Gate仍BLOCKED，研究后续任务见[路线图](ROADMAP.md)及[准入记录](DATA-GATE-2026-10-21.md)。最终Attempted标签政策、主数据采用、试点与生产契约迁移仍按既有决定处理。
