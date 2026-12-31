// 只在新工位分配时运行。规则区分要做的事、涉及的对象和需要旁证的弱线索。
function createStudioMatcher(){
 'use strict';
 const any=(...parts)=>new RegExp(parts.map(part=>part.source).join('|'));
 const rules={
  keyboard:{
   tag:/^(?:编程|开发|修复|排查|调试|联调|测试|发布|部署|运维|实现)$/,
   project:/启动器|客户端|桌面工具|开发工具|游戏开发|服务端|\b(?:launcher|desktop|client|server|webapp|frontend|backend|game|unity|godot)\b/,
   task:any(
    /调试|重构|编程|写.{0,6}(?:代码|脚本|程序)|单元测试|集成测试|内存泄[漏露]|卡死|死锁|编译失败|请求超时|点击事件/,
    /(?:闪退|崩溃|报错)(?!率|次数|数|占比)|(?:优化|加快|解决).{0,12}(?:加载|启动|响应)(?:性能|速度|耗时|缓慢|过慢)/,
    /(?:按钮|菜单|链接).{0,8}(?:无法点击|可点击|可以点击|点不动|没反应)/,
    /(?:修复|修好|解决|排查|定位).{0,20}(?:错误|异常|崩溃|缺陷|故障|代码|超时|失效|泄[漏露]|bug|白屏|黑屏|无响应|错位|溢出|无法关闭)/,
    /(?:\bui\b|界面|页面|窗口|按钮|弹窗|工具栏|菜单|控件|导航栏|对话框).{0,16}(?:错位|偏移|溢出|遮挡|截断|越界|无法关闭|不响应|响应式问题)/,
    /(?:实现|开发|改造|接入|适配).{0,12}(?:响应式|交互逻辑|事件处理|布局逻辑)|(?:回归|冒烟|端到端)测试|实机验证|真机联调/,
    /(?:构建|打包|签名|定位|发布|检查|修复|更新).{0,14}(?:安装包|安装程序|构建产物|更新器)|(?:测试服|正式服|客户端).{0,12}(?:更新|打包|部署)/,
    /(?:战斗|攻击|技能|伤害|碰撞|命中).{0,5}(?:交互|机制|判定|检测|逻辑|系统)|群体行为|智能仿真|行为树|寻路算法|状态机/,
    /(?:实现|接入|新增|开发|添加|加上).{0,16}(?:接口|功能|插件|自动保存|开关|按钮|api)/,
    /(?:插件|程序|面板|应用).{0,12}加.{0,10}(?:功能|开关|按钮)/,
    /\b(?:fix|debug|refactor|implement)\b.{0,28}\b(?:bugs?|errors?|tests?|api|code|crash|component|issue)\b/
   ),
   topic:any(
    /代码|程序开发|软件开发|客户端开发|前端|后端|接口|数据库|连接池|异步|线程池|中间件|依赖包|插件开发|调度器|自动化脚本|版本发布/,
    /安装包|构建产物|热更新|增量更新|灰度发布|启动器|更新器|持续集成|游戏逻辑|游戏开发|群体仿真|怪物生成|仇恨系统|联网同步/,
    /\b(?:bugs?|code|debug|refactor|bugfix|python|typescript|javascript|api|sdk|git|npm|react|vue|webview2|docker|ci\/cd)\b/
   ),
   clue:/程序|应用|进程|启动|客户端|页面|弹窗|按钮|点击|修复|跑测试|上传|部署|卡顿|关掉|开关|编译|服务端|插件|安装|打包|联调|适配|响应式|测试服|寻路|\b(?:app|server|build|tests?)\b/,
   activity:/^(?:执行命令|修改文件|查找文件)$/,
   bonus:10
  },
  paint:{
   tag:/^(?:设计|美术|视觉|插画|平面|界面|ui|uiux)$/,
   project:/设计系统|设计规范|美术资源|角色外观|\b(?:ui|uiux|ux|design|illustration)\b/,
   task:any(
    /插画|绘画|原画|抠图|修图|配色|留白|透明背景|表情包|宣传单/,
    /(?:画|绘制|设计|生成|制作|做).{0,14}(?:海报|封面|头像|角色形象|背景图|壁纸|图标|横幅|标志|图片|贴纸|水彩|草图|logo)/,
    /(?:布局|按钮|界面|背景|首页|主页|启动页).{0,8}(?:颜色|配色|样式|排布|美化|风格)/,
    /(?:界面|页面|网页|首页|设置页|登录页|导航|工具栏|按钮|控件|面板|\bui\b).{0,12}(?:布局与?排版|排版|视觉|外观|美化|更漂亮|样式统一)/,
    /(?:设计|优化|调整|重做).{0,10}(?:首页|设置页|登录页|界面|工具栏|页面).{0,5}布局/,
    /(?:角色|人物|群体|怪物|宠物).{0,10}(?:外观|造型|服饰|形象).{0,8}设计|角色立绘|立绘设计|(?:封面|海报|图标)设计/,
    /(?:ui\s*\/?\s*ux|交互|视觉|界面|ui).{0,8}(?:设计稿|设计规范|规范库|规范站|风格指南)|按钮\s*ui\s*(?:$|样式|改版|美化)/,
    /\b(?:illustrat(?:e|ion)|poster|logo|thumbnail|ui design|landing page|cover art)\b/
   ),
   topic:any(
    /海报|封面|平面设计|界面设计|视觉设计|图标|绘制|水彩|品牌视觉|版式设计|卡通|配图|线稿|矢量图|像素画|色调|手绘|主图/,
    /\bui\s*\/?\s*ux\b|交互规范|组件库|设计系统|界面布局|视觉规范|视觉统一|设计语言|色板|角色外观|角色造型|服装设计/,
    /(?:^|帮我|给我|请|再)画(?:个|一|几|只|幅|张)/,
    /\b(?:figma|photoshop|illustrator|sketch|icon|artwork)\b/
   ),
   clue:/布局|颜色|风格|构图|头像|色彩|画面|美术|样式|美化|图案|底色|设计稿|视觉|横幅|品牌|美工|背景|界面|皮肤|立绘|外观|\b(?:ui|ux)\b/
  },
  rover:{
   tag:/^(?:机械|机电|电路|硬件|装配|加工)$/,
   task:any(
    /装配|校核|公差|孔距|孔位|安装孔|受力|载荷|传动比|减速比|选型.{0,8}(?:电机|轴承)|走线|布线|加工图|结构设计|零件图/,
    /(?:设计|调整|优化|计算|加工).{0,14}(?:支架|机架|卡扣|齿轮|转速|桨叶|轴径)/,
    /\b(?:clearance|torque|tolerance|gear ratio|wiring)\b/
   ),
   topic:any(
    /机械|机甲|机电|齿轮|轴承|传动轴|卡扣|减速[器箱]|零件|(?<!聊天|对话|客服)机器人|无人机|电路|电机|舵机|螺栓|螺丝|扭矩|钣金|夹具|液压|桨叶|硬件|电源板/,
    /\b(?:cad|autocad|solidworks|robotics|pcb|gearbox|bearing|shaft|motor|cnc)\b/
   ),
   clue:/外壳|底座|支撑|支架|机身|结构|干涉|强度|壳体|装配|样机|打样|孔径|间距|加工/
  },
  orbit:{
   tag:/^(?:建模|三维|渲染|3d|动捕|绑定)$/,
   project:/三维资产|动画制作|\b(?:three\.?js|unity|unreal|gltf|animation)\b/,
   task:any(
    /(?<!数据|金融|数学|统计|概率|风险)建模|绑定骨骼|绑骨骼|骨骼绑定|展[开平].{0,4}uv|uv.{0,6}展开|烘焙|拓扑|法线|低模|低多边形|三维模型|打光/,
    /渲一|(?:做|创建|生成|优化|制作).{0,12}(?:三维|3d|渲染|材质|灯光|(?:场景|人物|角色|产品)模型)/,
    /动作库|动画衔接|动画重定向|动作重定向|骨骼动画|动作捕捉|角色动画|动作融合|蒙皮权重|穿模|口型同步|表情绑定/,
    /\b(?:modeling|modelling|retopology|rigging|uv mapping|lighting)\b/
   ),
   topic:any(
    /三维|渲染|材质球|贴图|几何节点|光线追踪|多边形|面数|网格细分|效果图|游戏场景|粒子系统|(?:模型|场景).{0,12}(?:材质|灯光|光照)/,
    /\b(?:3d|blender|cinema 4d|c4d|houdini|unreal engine|ue[45]|maya|zbrush|gltf|fbx)\b/,
    /unity.{0,10}(?:场景|引擎|材质|光照|scene|shader)/
   ),
   clue:/(?<!语言|学习|大|预测|算法)模型|骨骼|灯光|网格|镜头|光照|场景|材质|着色|相机|\b(?:mesh|shader|unity)\b/
  },
  research:{
   tag:/^(?:探索|研究|调研|选型|评估|考察|检索)$/,
   task:any(
    /调研(?!的?(?:报告|结果|结论|数据|材料|文档|笔记|记录))|文献综述|论文精读|检索|查证|核实|查阅|查资料|查找资料/,
    /(?:搜集|搜寻|收集|搜索|查找|整理).{0,12}(?:论文|专利|出处|资料|来源|文献|官方|证据)/,
    /(?:比较|对比|研究|评估).{0,20}(?:方案|产品|框架|模型|优劣|优缺点|技术|差异|规范|可行性|提示词)/,
    /(?:复核|核对|查明).{0,12}(?:文献|引用来源|出处|证据)|(?:方案|工具|技术)选型/,
    /(?:查一?[查下]|查询|找一?下|找找).{0,12}(?:官方|说法|来源|专利|依据)|(?:哪些|有没有).{0,12}(?:开源|替代|竞品|同类)/,
    /\b(?:research|literature review|compare|investigate|fact check)\b/
   ),
   topic:any(
    /研究|综述|文献|资料搜集|竞品|同类产品|专利|开源方案|替代品|行业报告|可行性分析|官方说明|市场规模/,
    /\b(?:survey|benchmarking|papers|literature)\b/
   ),
   clue:/查找|查下|搜索|资料|出处|对比|区别|原理|依据|有哪些|怎么选|分析一下|优缺点|论文|来源|可行性|提示词|评估|调研方向/,
   activity:/^搜索资料$/,
   bonus:20
  },
  office:{
   tag:/^(?:办公|文档|写作|翻译|统筹|协调|总控|管理)$/,
   task:any(
    /写作|翻译|译成|撰写|润色|校对|起草|(?<!模)拟(?:定|写|一份)/,
    /^(?!.*(?:界面|页面|网页|首页|设置页|登录页|工具栏|导航|按钮|控件|面板|\bui\b)).*排版/,
    /(?:组长|团队|项目|进度|人员|工作|任务).{0,6}(?:协调|统筹|分工|拆分|排期)|开组讨论|分配任务|成员分工|(?:周会|例会|讨论)纪要/,
    /(?:写|整理|输出|生成|做|制作|精简|改写).{0,18}(?:材料|申请|稿件|邮件|公告|指南|纪要|总结|报告|汇报|手册|方案书|ppt|文档|合同|周报|要点|演讲稿|产品介绍|简介|说明书)/,
    /(?:调整|修改|改一?下).{0,14}(?:措辞|文案|行文)/,
    /\b(?:proofread|translate|translation|draft|rewrite|summarize)\b/
   ),
   topic:any(
    /文档|合同|协议书|会议纪要|演示文稿|幻灯片|简历|周报|月报|邮件|说明书|投标书|招标文件|演讲稿|发言稿|新闻稿|操作手册|文案|行政办公|采购协议|申请书|公文/,
    /工作安排|任务分配|会议安排|项目管理|\b(?:word|powerpoint|pptx?|docx?|pdf|slides?|resume|meeting minutes|email)\b/
   ),
   clue:/汇报|格式|编辑|整理|例会|开会|段落|公告|提纲|措辞|模板|稿子|协调|排期|统筹|分工|批量迁移/
  },
  media:{
   tag:/^(?:视频|音频|影音|剪辑|配音|后期|录制)$/,
   task:any(
    /剪辑(?!(?:软件|插件|程序|工具|功能|器))|剪成|剪短|剪掉|剪去|转场|转码|配音|混音|降噪|去噪|分镜/,
    /(?:对齐|校正|添加|加上|生成|制作|录制?).{0,14}(?:音效|旁白|字幕|配乐|音乐|音轨)|(?:去掉|去除|降低|消除).{0,12}(?:底噪|噪音|杂音|人声)/,
    /(?:配上|配个).{0,6}(?:旁白|音效|音乐)|(?:片段|素材).{0,12}(?:合并|拼成|拼接)/,
    /(?:导出|转换成|剪|制作|录制).{0,12}(?:视频|音频|短片|宣传片|mp[34]|mov|wav)/,
    /\b(?:transcode|voiceover|dubbing|subtitles?|footage|video editing)\b/
   ),
   topic:any(
    /视频|音频|音效|字幕|音乐|录音|影视|播客|片头|片尾|时间码|音量|背景人声|短片|短剧|宣传片|音轨|旁白/,
    /\b(?:video|audio|ffmpeg|premiere|podcast|davinci resolve|mp[34]|wav)\b/
   ),
   clue:/片段|素材|成片|节奏|画幅|帧率|无损|音质|竖屏|横屏|配乐|人声|底噪|音色/
  },
  analysis:{
   tag:/^(?:数据|统计|报表|数据分析|数据清洗|可视化)$/,
   task:any(
    /数据分析|数据清洗|可视化|统计(?!数据|报表|图表|功能|建模)|趋势分析|分组.{0,6}(?:汇总|求和)|按.{1,10}汇总|透视表/,
    /(?:分析|计算|算一?下|汇总|比较|预测).{0,20}(?:销量|数量|次数|分布|占比|均值|平均|变化|营收|收入|销售额|利润|趋势|人数)/,
    /(?:分析|计算|算一?下|汇总|比较|预测).{0,20}(?:使用|命中|转化|复购|成功|失败|增长|点击|完成|通过|流失|留存|占用|播放|回报|负载|崩溃|闪退|报错)率/,
    /(?:清理|去除|处理).{0,12}(?:空值|缺失值|重复行|重复记录|离群值)/,
    /(?:绘制|生成|制作|做|画).{0,12}(?:图表|曲线|柱状图|饼图|折线图|散点图|报表)/,
    /\b(?:data analysis|analy[sz]e|pivot table|visuali[sz]ation)\b/
   ),
   topic:any(
    /统计数据|统计建模|数据建模|报表|图表|数据集|仪表盘|电子表格|柱状图|饼图|折线图|(?:营收|利润|销售|收入|客流).{0,8}(?:增长|上涨|下降|下滑|波动)/,
    /转化率|留存率|流失率|客单价|销售额|同比|环比|缺失值|相关性|回归分析|数据看板/,
    /\b(?:analytics|excel|xlsx?|csv|pandas|sql|revenue|dashboard|tableau)\b/
   ),
   clue:/数据|表格|计算|销量|增长|求和|汇总|趋势|占比|均值|分布|分组|清洗|明细|重复行|记录/
  }
 };
 const themes=Object.keys(rules);
 // 每段文本每类最多计一次，重复关键词不加分。限制扫描长度，兼容全角和英文项目名。
 const normalize=value=>typeof value==='string'
  ?value.slice(0,384).normalize('NFKC').toLowerCase().replace(/[_-]+/g,' ').replace(/\s+/g,' ').trim():'';
 // 识别「日期或组名｜类别｜任务」和「【类别】任务」。普通句子里的同名词不作标签。
 function parseTitle(text){
  const parts=text.replace(/【([^】]{1,8})】|\[([^\]]{1,8})\]/g,'|$1$2|').split('|').map(s=>s.trim()).filter(Boolean);
  for(let i=Math.min(1,parts.length-2);i>=0;i--){
   const tag=parts[i];
   if(tag!=='优化'&&!themes.some(key=>rules[key].tag.test(tag)))continue;
   const title=parts.slice(i+1).join(' ');
   if(/^(?:继续|待定|待补充|下一步|未命名)$/.test(title))return {tag:'',title};
   return {tag,title}
  }
  return {tag:'',title:text}
 }
 function strength(rule,text){
  if(!text)return 0;
  if(rule.task.test(text))return 10;
  if(rule.topic.test(text))return 6;
  return rule.clue.test(text)?3:0
 }
 function score(rule,title,step,project,activity,tag){
  const a=strength(rule,title),b=step===title?0:strength(rule,step);
  // 明确的任务动作优先，标题比中间步骤高一档。同一字段有两个明确任务时保留并列。
  if(a===10||(/^(?:修复|排查|优化|开发|实现|评估|设计)$/.test(tag)&&rule.task.test(tag+title)))return 120;
  if(b===10)return 100;
  const tagged=rule.tag.test(tag);
  // 研究、探索等标签本身说明任务方向。「设计」「发布」「修复」还需要对象佐证。
  if(tagged&&/^(?:研究|调研|探索|编程|美术|插画|建模|三维|剪辑|文档|翻译|数据分析|机械)$/.test(tag))return 80;
  if(!a&&!b)return 0;
  // 只有主题或弱线索时，计划按八成计分，第二条线索按三成补充。
  // 项目与活动只作旁证，所有补分加起来也不能超过明确的任务动作。
  let points=Math.max(a*10,b*8)+Math.min(a,b)*3;
  if(tagged)points+=32;
  if(project&&project!==title&&project!==step){
   points+=rule.project?.test(project)?28:Math.min(28,strength(rule,project)*6);
  }
  if(rule.activity?.test(activity))points+=rule.bonus;
  return Math.min(80,points)
 }
 function candidates(row){
  const {title,tag}=parseTitle(normalize(row.title)),step=normalize(row.step),project=normalize(row.project);
  const scores=themes.map(key=>score(rules[key],title,step,project,row.activity,tag));
  const best=Math.max(...scores);
  // 48 分相当于计划中一次明确的主题。相差不足一档时，保留有依据的候选。
  if(best<48)return [];
  const near=themes.filter((_,i)=>best-scores[i]<20);
  if(near.length===1)return near;
  const supported=near.filter(key=>scores[themes.indexOf(key)]>=48);
  return supported.length>1?supported:[]
 }
 function match(row){
  const options=candidates(row);
  if(options.length===1)return options[0]
 }
 return {themes,candidates,match}
}
