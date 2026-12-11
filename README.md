# 📡 爆款雷达 · 网页版(不用碰终端)

每周自动抓竞对 IG + FB + TikTok + 小红书 爆款 → 转录口播 → AI 拆解 → **改写成你自己语气的口播稿** → 生成可拖拽管理的 dashboard。

**这个版本全程在网页上点鼠标就能装好,不用打任何指令。** 照下面 6 步走,约 20 分钟。

---

## 开始前:准备 4 个账号(建议课前先建好)

- **GitHub**(github.com)— 免费,存代码 + 每周自动运行
- **Supabase**(supabase.com)— 免费,数据库。注册时选 *Continue with GitHub* 最快
- **Google AI Studio**(aistudio.google.com)— 免费,用 Google 账号登录就行。给 AI 拆解 + 我的稿用的 Gemini 钥匙
- **Apify**(apify.com)— 唯一收费,约 $5/月,负责抓 IG

---

## 第 1 步 · 复制这个模板到你的账号

1. 回到这个仓库最上面,点绿色按钮 **「Use this template」→「Create a new repository」**
2. Repository name 填你想要的名字(例:`my-viral-radar`)
3. 选 **Public**(免费版要公开才能出网页)
4. 点 **Create repository**

✅ 几秒钟你就有了一份自己的副本,全程鼠标,没碰终端。

---

## 第 2 步 · 建 Supabase 数据库

1. 到 supabase.com → **New project**(Region 选 Singapore,数据库密码自己存好)
2. 左边点 **SQL Editor** → New query
3. 打开你仓库里的 `schema.sql`,**整段复制**贴进去
4. **全篇只改最底下这 5 行**,换成你要追踪的竞对 IG 账号:

   ```sql
   insert into competitors (username, tracker, active) values
     ('换成竞对1', 'IG', true),
     ('换成竞对2', 'IG', true),
     ('换成竞对3', 'IG', true),
     ('换成竞对4', 'IG', true),
     ('换成竞对5', 'IG', true)
   on conflict do nothing;
   ```

   ⚠️ **只要账号名**,不要 `@`,不要链接。填 `nike` 对,填 `@nike` 或 `instagram.com/nike` 抓不到。

5. 点 **Run**,看到 Success
6. 左边点 **Table Editor**,确认 `posts` 和 `competitors` 两张表都在,`competitors` 里是你的 5 个竞对、`active` 都打了勾

> 💡 **8–15 个竞对**才撑得起一个每周有东西看的看板。想多加就复制上面任意一行、改账号名。

> ✅ 这段可以安全重复跑 —— 不会删任何数据,也不会产生重复竞对。以后要加竞对,跑 `加竞对.sql` 那一小段,或到 Table Editor 直接加行。

> ⚠️ 里面「安全锁」那段不要删减——公开钥匙只能读数据、改状态,删不掉你的数据。

---

## 第 3 步 · 复制 3 把 Supabase 钥匙

Supabase 左下角 **Settings → API Keys**,复制三样(先放记事本):

| 名字 | 长这样 |
|---|---|
| Project URL | `https://xxxx.supabase.co` |
| **Publishable key** | `sb_publishable_` 开头 |
| **Secret key** | `sb_secret_` 开头(**私密**,只进下一步的 Secrets)|

---

## 第 4 步 · 在你的仓库填钥匙和名字(网页操作)

到**你的仓库** → **Settings** → 左边 **Secrets and variables** → **Actions**。

**先点 Secrets 分页,New repository secret,加这 5 个**(名字要一模一样):

| Secret 名字 | 值 |
|---|---|
| `SUPABASE_URL` | 第 3 步的 Project URL |
| `SUPABASE_ANON_KEY` | 第 3 步的 **publishable key**(变量名没改)|
| `SUPABASE_SERVICE_ROLE_KEY` | 第 3 步的 **secret key**(变量名没改)|
| `APIFY_TOKEN` | Apify → Settings → API & Integrations 里的 token |
| `GEMINI_API_KEY` | aistudio.google.com → 左边 **Get API key** → **Create API key** → 复制(`AIza` 开头,免费) |

> `GEMINI_API_KEY` 是 AI 拆解和「我的稿」用的。免费档每天有次数上限,这个系统一周只用一百来次,够用;用完了隔天自动补。
>
> 可选第 6 个:`ANTHROPIC_API_KEY`(Claude 的 API key,付费)。设了就优先用 Claude,质量更好、不受免费额度限制;没设就用 Gemini。

**再点 Variables 分页,New repository variable,加这 2 个:**

| Variable 名字 | 值(例) |
|---|---|
| `BRAND` | 你系统的名字,例:`Yoga Radar` |
| `SYNC_DAY` | 例:`每周一`(显示在网页页脚) |

> 贴进网页输入框不会像终端那样贴烂,放心贴。

---

## 第 5 步 · 开网页(GitHub Pages)

到**你的仓库** → **Settings** → 左边 **Pages**:

- Source 选 **Deploy from a branch**
- Branch 选 **main**,文件夹选 **/docs**,点 **Save**

（现在 `docs/` 还没生成,先这样设着,跑完第 6 步网页就会出来。）

---

## 第 6 步 · 首次运行

1. 到**你的仓库** → **Actions** 分页,如果看到提示就点 **「I understand my workflows, enable them」**
2. 左边点 **Sync Content** → 右边 **Run workflow** → 绿色 Run workflow
3. 等它跑完(几分钟)。之后会自动接力:转录 → AI 拆解 → 生成网页,整个首跑大约 **20-60 分钟**,去忙别的就好
4. 全部跑完后,打开你的网址:**`https://<你的用户名>.github.io/<仓库名>/`**

✅ 看到爆款卡片、能播放、能拖拽改状态 = 成功。手机也能开,改状态不用密码。

---

## 装好之后

- 📅 每周一自动更新(想改时间:编辑 `.github/workflows/sync.yml` 里的 cron 那行)
- 🎬 每张卡片有 **我的稿** 按钮:AI 已经把这条爆款改写成**你的语气**的口播稿,点一下复制就能拍(怎么调语气见下面)
- ➕ 加/停竞对:Supabase → Table Editor → `competitors` 表加一行(active 打勾)或取消勾
- 🤖 系统每周自动推荐相关账号进 competitors(active 未勾),觉得好就勾
- 💰 费用:Apify 免费方案每月自带 $5 额度(不用绑卡),7 个竞对实测约 $1.1/月,一般用不完

## 🎬 我的稿:把爆款改写成你的口播稿(不用改代码)

系统每周除了 AI 拆解,还会把每条爆款**按你的人设、语气、受众和红线**改写成一段 30-60 秒、可以直接对着镜头念的中文口播稿,放在卡片上绿色的「🎬 我的版本」里;点 **我的稿** 一键复制,点 **Brief** 也会一起带上。

**第一次一定要做的:告诉 AI 你是谁。**

1. 回到安装页第 6 步,把上一堂课的 `voice-guide.md` 和 `business-context.md` 放进去,下载拼好的 `brand_voice.md`
2. 到**你的仓库**首页 → **Add file** → **Upload files**,把 `brand_voice.md` 拖进去
3. 点绿色 **Commit changes**
4. 让 AI 用新语气**重刷**已经生成的稿子:Actions → 左边 **Rewrite To My Voice** → Run workflow → `rewrite_all` 填 `1` → 绿色 Run workflow。等几分钟,再去 Actions → **Deploy Dashboard** → Run workflow 刷网页

之后每周新抓到的帖子会自动带上你语气的稿子,不用再管。以后想换语气就重复 1-4。

> 💡 仓库里还没有 `brand_voice.md` 之前,AI 只会套一个通用人设写,AI 拆解的「改编角度」也很笼统——能用,但不像你,所以第一次务必做。
> 💡 用的是第 4 步那把免费的 `GEMINI_API_KEY`;有 Claude key 的加 `ANTHROPIC_API_KEY` 会优先用 Claude,稿子更像人话。
> 💡 `brand_voice.md` 一个文件管两件事:【我的生意】决定 AI 拆解的「改编角度」,整份决定「我的稿」的语气。以前设过的 `NICHE` 变量可以留着,只在没有 `brand_voice.md` 时才用到。

## 卡住了

| 现象 | 怎么办 |
|---|---|
| 网页 404 | 先等首跑完整结束;再看 Actions 里有没有红色失败的 workflow |
| 卡片上没有「我的稿」按钮(但有 AI 拆解) | ① 这条帖子没有口播稿也没有像样的文案,AI 没材料改;② 首跑还没跑到这一步,等下周或去 Actions → **Rewrite To My Voice** 手动跑;③ 老学员用旧 `schema.sql` 建的表没有 `my_script` 这一列——看 Actions 里 Analyze Posts 的日志,它会告诉你要贴的那一句 SQL |
| 抓到 0 条 | 打开 Actions → Sync Content 的日志,看那张**逐个账号的表格**:`抓到` 是 0 = 账号名拼错或 active 没勾;`抓到` 有数但 `入选` 是 0 = 门槛太严,照下面「内容太少怎么调」加 Variables |
| 内容太少 | 见下面「内容太少怎么调」 |
| AI 拆解空 / 没有「我的稿」 | ① Secrets 里没加 `GEMINI_API_KEY`(名字要一模一样);② Gemini 免费额度当天用完,隔天自动补;③ 看 Actions → **Analyze Posts** 的日志:第一行 `[Provider]` 是不是 gemini,每条后面 `FAILED: HTTP` 几 |
| 网页标题还是「爆款雷达」 | Variables 里的 `BRAND` 没设或拼错,设好后 Actions 里重跑 Deploy Dashboard |

## 内容太少怎么调(不用改代码)

系统**已经**把每个竞对最近 60 天的 50 条帖子全抓下来了——Apify 的钱早就花了,只是大部分在入库前被筛掉。所以**放宽门槛完全不额外花钱**。

判定规则(满足**任意一条**就入库,不是全部满足):

1. 互动率 `(赞+评)/粉丝` ≥ `MIN_ER`
2. 评论数 ≥ `MIN_COMMENTS`
3. 互动数 ≥ `OUTLIER_X` × **该账号自己的中位互动**(所以 1000 粉的小号跟自己比,不跟 50 万粉的比)

另外每个账号**保底** `TOP_N_PER_COMP` 条、**封顶** `MAX_PER_COMP` 条,避免一个大号刷屏。

想要更多内容,到**你的仓库** → Settings → Secrets and variables → Actions → **Variables** 分页,New repository variable,加你要改的那几个:

| Variable | 默认 | 想要更多内容就改成 | 作用 |
|---|---|---|---|
| `MIN_ER` | `0.02` | `0.01` | 互动率门槛,2% → 1% |
| `MIN_COMMENTS` | `15` | `8` | 评论数门槛 |
| `MIN_ENGAGE` | `20` | `10` | 噪音底线(赞+评太少的直接丢) |
| `OUTLIER_X` | `1.5` | `1.2` | 超出自家中位数多少倍算爆 |
| `TOP_N_PER_COMP` | `3` | `5` | 每个账号保底几条 |
| `MAX_PER_COMP` | `15` | `25` | 每个账号最多几条 |
| `DAYS_BACK` | `60` | `90` | 回看多少天(**不额外花钱**) |
| `RESULTS_LIMIT` | `50` | `80` | 每个账号抓多少条(⚠️ **这个会加钱**) |

改完到 Actions → Sync Content → Run workflow 重跑即可。

> 💡 最省钱的三个旋钮是 `MIN_ER`、`MIN_COMMENTS`、`DAYS_BACK`——它们只决定「已经抓到的东西留不留」,不决定「抓多少」。只有 `RESULTS_LIMIT` 会真的加 Apify 账单。

> 💡 还是太少?那就是**竞对不够**。到 Supabase → Table Editor → `competitors` 表多加几行。系统每周会自动推荐相关账号(active 未勾),勾上就开始追踪。8–15 个竞对是比较舒服的量。

---

## 三条红线

1. **secret key**(`sb_secret_` 开头)只进 Secrets,不要贴到别处或发群里
2. 仓库是 Public——竞对数据和 AI 拆解任何人拿到链接都能看到,介意就别用免费版
3. `schema.sql` 里的安全锁那段不要删

---

## ➕ 加 Facebook 竞对(同一个网页,多一个 FB 分页)

装好 IG 版之后,FB **不用另外装**,也不用加新钥匙 —— 同一个 Apify / Supabase / Gemini。

1. Supabase → **SQL Editor** → New query,贴这段(换成你的 FB 专页)→ **Run**:

   ```sql
   insert into competitors (username, tracker, active) values
     ('https://www.facebook.com/竞对专页1', 'FB', true),
     ('https://www.facebook.com/竞对专页2', 'FB', true)
   on conflict do nothing;
   ```

   - `tracker` 一定填 **`FB`**(大写)
   - 贴专页链接、或只填链接里的名字都可以
   - 只抓得到**公开专页(Page)**,个人号、群组抓不到

2. 仓库 → **Actions** → **Sync Content** → **Run workflow**。跑完五个全绿,网页上方会出现 **全部 / IG / FB** 切换,卡片左上角有 `FB` 标签。

| 想调的 | 怎么做 |
|---|---|
| FB 每个专页抓几条 | Variables 加 `FB_RESULTS_LIMIT`(不加就跟 `RESULTS_LIMIT`,预设 50)—— 影响 Apify 花费 |
| 停一个 FB 专页 | Supabase → competitors → 那一行 `active` 取消勾 |

**FB 跟 IG 的差别**

- 「赞」= FB 所有表情反应(👍❤️😆…)加起来,粉丝数 = 专页粉丝(followers)。公式跟 IG 一样,所以两边可以一起排
- 视频口播稿用 yt-dlp 下载 FB 视频再转录;少数视频 FB 不让下载,会显示没有口播稿,但 AI 拆解照样用文案做
- 网页里 FB 帖子用 Facebook 官方 embed 播放
- FB 那一步出错不会挡住 IG —— IG 的转录、拆解、网页照样更新

---

## ➕ 加 TikTok 竞对(同一个网页,多一个 TikTok 分页)

跟 FB 一样**不用另外装**,也不用加新钥匙 —— 同一个 Apify / Supabase / Gemini。

1. Supabase → **SQL Editor** → New query,贴这段(换成你的 TikTok 账号)→ **Run**:

   ```sql
   -- 让数据库存得下 播放 / 分享 / 收藏(只需跑一次,重跑也没事)
   alter table posts add column if not exists views  bigint;
   alter table posts add column if not exists shares integer;
   alter table posts add column if not exists saves  integer;

   insert into competitors (username, tracker, active) values
     ('竞对TikTok账号1', 'TT', true),
     ('https://www.tiktok.com/@竞对TikTok账号2', 'TT', true)
   on conflict do nothing;
   ```

   - `tracker` 一定填 **`TT`**(大写)
   - 填账号名、带 `@`、或贴**主页**链接都可以
   - ❌ 不要贴视频链接,也不要贴 `vm.tiktok.com` 短链接(里面没有账号名,会被跳过)
   - 只抓得到**公开账号**

2. 仓库 → **Actions** → **Sync Content** → **Run workflow**。跑完五个全绿,网页上方会多一个 **TikTok** 切换(有 TikTok 帖子才会出现),卡片上有 `TikTok` 标签。

| 想调的 | 怎么做 |
|---|---|
| 每个账号抓几条 | Variables 加 `TT_RESULTS_LIMIT`(**预设 20**,不跟 `RESULTS_LIMIT`)—— 直接影响 Apify 花费 |
| 只重抓 TikTok(不动 IG / FB) | Run workflow 时把 **只抓 TikTok** 打勾 —— 不会再花 IG / FB 那一份钱 |
| 只想试抓几条 | Run workflow 时在 **这一次 TikTok 每个账号抓几条** 填数字(例:`2`),只影响这一次 |
| TikTok 账号发得少、60 天内没东西 | Variables 加 `TT_DAYS_BACK`(例:`180`)—— 只放宽 TikTok 的回看天数,IG / FB 不变,不额外花钱 |
| 停一个 TikTok 账号 | Supabase → competitors → 那一行 `active` 取消勾 |
| 按播放数排 | 网页排序选 **按 播放数 (TikTok)** |

**TikTok 跟 IG 的差别**

- 卡片多三个数字:**▶ 播放数、🔖 收藏数、↗ 分享数**(IG / FB 拿不到,所以只有 TikTok 有)
- 🔥 Viral Score 和「爆款倍数」公式跟 IG 一样:(赞 + 评论×3) ÷ 粉丝,每个账号跟**自己**的中位数比,所以三个平台可以一起排
- 粉丝数跟着视频一起抓回来,只跑一次 Apify,不像 IG 要先跑一次主页
- 视频用 TikTok 官方播放器;口播稿用 yt-dlp 下载视频再转录。TikTok 偶尔会挡下载,那条就没有口播稿,AI 拆解照样用文案做
- 置顶视频不抓(通常是很旧的,抓了也会被 60 天规则丢掉,白花钱)
- 图文轮播(Photo Mode)会抓进来,但没有口播稿
- TikTok 那一步出错不会挡住 IG / FB

**💰 TikTok 花多少钱**

TikTok 的 Apify 抓取器是**按条收费**:免费方案每条约 $0.0037。

| 追踪几个账号 | 每周一次(每个 20 条) | 一个月 |
|---|---|---|
| 3 个 | 约 $0.22 | 约 $0.9 |
| 5 个 | 约 $0.37 | 约 $1.5 |
| 10 个 | 约 $0.74 | 约 $3 |

Apify 免费方案每月 $5,IG + FB + TikTok 是**一起算**的。

**🔒 已经帮你锁了上限**:TikTok 每跑一次最多花 **$0.75**,到了 Apify 会自动停,不会多扣。一个月四次最多 $3,加上 IG / FB 还在免费的 $5 里面。账号太多超过上限时,系统会自动改成每个账号少抓几条(日志里会写),不会报错。

真的想抓更多:Variables 加 `TT_MAX_USD`(例:`1.5`)—— 但这样就可能超出免费额度。建议 TikTok 先放 3–5 个。

---

## ➕ 加 小红书 竞对(同一个网页,多一个 小红书 分页)

跟 FB / TikTok 一样**不用另外装**,也不用加新钥匙 —— 同一个 Apify / Supabase / Gemini。

1. Supabase → **SQL Editor** → New query,贴这段(换成你要追踪的小红书博主)→ **Run**:

   ```sql
   -- 让数据库存得下 收藏 / 分享 / 账号昵称(只需跑一次,重跑也没事)
   alter table posts add column if not exists views  bigint;
   alter table posts add column if not exists shares integer;
   alter table posts add column if not exists saves  integer;
   alter table posts add column if not exists author_name text;

   insert into competitors (username, tracker, active) values
     ('https://www.xiaohongshu.com/user/profile/博主1的ID', 'XHS', true),
     ('https://xhslink.com/m/博主2的短链接', 'XHS', true)
   on conflict do nothing;
   ```

   - `tracker` 一定填 **`XHS`**(大写)
   - `username` 贴博主的**主页链接**,两种都可以:
     - 电脑网页版:打开博主主页,复制网址(`xiaohongshu.com/user/profile/…`)
     - 手机 App:博主主页右上角 **··· → 复制链接**(`xhslink.com/…` 短链接)。第一次同步时系统会自动换成正式主页链接存回表里
   - ❌ 不要贴**笔记**链接,不要只填**昵称**(小红书昵称会重名,系统认不出是谁)
   - 只抓得到**公开账号**

2. 仓库 → **Actions** → **Sync Content** → **Run workflow** → 把 **只抓 小红书** 打勾 → 绿色 Run workflow。跑完后面几个自动接力,网页上方会多一个 **小红书** 切换(有小红书笔记才会出现),卡片上有 `小红书` 标签。

| 想调的 | 怎么做 |
|---|---|
| 每个账号抓几条 | Variables 加 `XHS_RESULTS_LIMIT`(**预设 10**)—— 直接影响 Apify 花费 |
| 只重抓 小红书(不动 IG / FB / TikTok) | Run workflow 时把 **只抓 小红书** 打勾 |
| 只想试抓几条 | Run workflow 时在 **这一次 小红书 每个账号抓几条** 填数字(最少 `5`),只影响这一次 |
| 博主发得少、60 天内没东西 | Variables 加 `XHS_DAYS_BACK`(例:`180`)—— 只放宽小红书的回看天数,不额外花钱 |
| 停一个小红书账号 | Supabase → competitors → 那一行 `active` 取消勾 |
| 按收藏数排 | 网页排序选 **按 收藏数** |

**小红书跟 IG 的差别**

- 小红书**没有官方播放器**,所以卡片显示的是**封面图**,点封面(或卡片右下的 ↗)开小红书原帖看。封面会存一份到你的 Supabase Storage(`covers` 公开桶,自动建),所以不会过期
- 卡片上显示的是博主**昵称**;笔记的**标题**当作 Hook(粗体那一行),下面是正文
- 卡片多两个数字:**🔖 收藏数、↗ 分享数**。小红书不公开播放数,所以没有 ▶
- 🔥 Viral Score 和「爆款倍数」公式跟 IG 一样:(赞 + 评论×3) ÷ 粉丝,每个账号跟**自己**的中位数比
- 视频笔记会转录成口播稿;图文笔记没有口播稿,AI 拆解和「我的稿」用标题 + 正文做
- 置顶的旧笔记会被 60 天规则丢掉
- 小红书那一步出错不会挡住 IG / FB / TikTok

**💰 小红书花多少钱**

小红书的 Apify 抓取器**按条收费**:每条笔记 $0.003,每个账号每次再收 $0.02(主页 + 粉丝数),每跑一次 $0.005。超过 60 天的旧笔记在收费前就被筛掉,不花钱。

| 追踪几个账号 | 每周一次(每个 10 条) | 一个月 |
|---|---|---|
| 3 个 | 约 $0.16 | 约 $0.7 |
| 5 个 | 约 $0.27 | 约 $1.1 |
| 10 个 | 约 $0.53 | 约 $2.1 |

Apify 免费方案每月 $5,IG + FB + TikTok + 小红书是**一起算**的 —— 四个平台都开满很容易超,建议小红书先放 3–5 个,或把 TikTok 的账号减一些。

**🔒 已经帮你锁了上限**:小红书每跑一次最多花 **$0.75**。账号太多超过上限时,系统会先把每个账号降到 5 条,还超就跳过排在后面的账号(日志里会写),不会报错。想抓更多:Variables 加 `XHS_MAX_USD`(例:`1.5`)。

> 💡 每个账号最少抓 5 条(抓取器自己的下限);Apify 免费方案每次运行最多给 20 条笔记,所以系统会自动把账号分成几次抓(例:每个 10 条 = 每次 2 个账号),不用你管。付费方案想一次抓完:Variables 加 `XHS_NOTES_PER_RUN`(例:`200`)。

> ⚠️ 小红书抓取器是 Apify 上的第三方工具(`memo23/xiaohongshu-all-in-one-scraper`),不是 Apify 官方出的。哪天它失效了,Sync Content 日志里会印出它自己的报错;换工具要改 `sync_content.py` 里小红书那一段的栏位对应。
