# 个人助理 · 鸿蒙客户端（ArkTS）

原生鸿蒙客户端，连接现有的 personal-assistant 后端。首版功能：**对话 + 事件档案浏览**。

> 当前状态：开发期配置，后端走**明文 HTTP**（`http://137.74.174.80:8765`）。账号密码与对话内容在公网明文传输，有被窃听风险，仅建议自己测试用。正式使用前请按文末「切换 HTTPS」改造。

---

## 一、环境搭建（从零开始）

### 1. 开发者账号
1. 打开 [华为开发者联盟](https://developer.huawei.com/consumer/cn/)，注册账号并完成**实名认证**（个人即可，需身份证）。
2. 这一步必须做，真机调试签名依赖它。

### 2. 安装 DevEco Studio
1. **只从官网下载**：https://developer.huawei.com/consumer/cn/deveco-studio/
   - 不要用第三方"加速版"，容易装到旧版或捆绑软件。
2. 选最新版（当前 **26.0.1.450**，2026-11 发布，API 26）。
3. macOS 要求：系统 12 以上，建议 16G 内存、100G 可用空间。
4. 首次启动会提示下载 HarmonyOS SDK（约 2–4GB），保持网络畅通，等它装完。
5. 欢迎页点 **Diagnose** 跑一次环境诊断，全绿再继续。

### 3. 真机调试签名（最关键的一关）
1. 手机开启"开发者模式"和"USB 调试"（一般在"设置 → 关于手机 → 连点版本号"开启开发者模式），USB 连到 Mac。顶部工具栏的"无设备"下拉应显示你的手机型号，DevEco 会自动注册设备 UDID。
2. 先确保 Mac 系统时间与北京时间一致（不一致会导致签名失败）。
3. 右上角点头像登录华为账号（也可用签名界面里的 **Sign In**）。
4. 顶部菜单栏 **File → Project Structure... → Project → Signing Configs**，勾选 **Automatically generate signature**，点 **OK**，自动生成调试证书和 Profile。

> 签名是新手卡得最久的一步。若报 "SDK 版本与设备系统版本不匹配"，把 `build-profile.json5` 里的 `compatibleSdkVersion` / `targetSdkVersion` 改成和你手机系统一致的版本。

---

## 二、导入工程

1. DevEco Studio → File → Open，选择本目录 `mobile/harmony`。
2. 等待 Hvigor 同步依赖（首次可能较慢）。
3. 确认 `AppScope/app.json5` 里的 `bundleName`（当前 `com.tlbbrrrrr.personalassistant`）是唯一的；若提示冲突，改成一个你自己的包名（如 `com.yourname.pa`）。
4. 连接真机，点运行 ▶，App 装到手机上。

---

## 三、服务器地址配置

- 默认地址写在 `entry/src/main/ets/common/AppConfig.ets` 的 `serverBase`。
- App 登录页点「服务器设置」也能改，改后会保存到本地，下次启动沿用。
- 后端接口一览（客户端已全部对接）：

| 用途 | 接口 | 鉴权 |
|---|---|---|
| 探测登录态 | `GET /web/session` | 免 |
| 登录 | `POST /web/login` | 账号密码 |
| 对话 | `POST /web/chat` | Cookie `pa_session` |
| 事件档案 | `GET /web/bootstrap` | Cookie |
| 诗词每日一首 | `GET /web/poetry/daily` | Cookie |
| 诗词检索 | `GET /web/poetry/search` | Cookie |
| 飞花令 | `GET /web/poetry/feihualing` | Cookie |
| 收藏/取消 | `POST/DELETE /web/poetry/{id}/favorite` | Cookie |

- 后端账号密码就是网页版那套（`ASSISTANT_WEB_USERNAME` / `ASSISTANT_WEB_PASSWORD`，默认 `rtt`）。

---

## 四、代码结构

```
entry/src/main/ets/
├── entryability/EntryAbility.ets   应用入口
├── common/
│   ├── AppConfig.ets               服务器地址 + Cookie 持久化
│   └── Format.ets                  时间显示（按精度友好展示）
├── api/ApiClient.ets               网络层 + 手动管理 pa_session Cookie
├── model/Types.ets                 数据模型（对照 web/src/types.ts）
└── pages/
    ├── Index.ets                   入口：登录态判断
    ├── LoginPage.ets               登录页
    ├── ChatPage.ets                对话页（底部导航：对话/档案/诗词）
    ├── EventsPage.ets              事件档案页
    └── PoetryPage.ets              诗词页（每日一首/检索/飞花令/收藏）
```

诗词 API 也在 `ApiClient` 里：`poetryDaily`、`poetrySearch`、`poetryFeihualing`、
`poetryFavorites`、`poetryMeta`、`poetryFavorite`、`poetryUnfavorite`。

原生 App 和网页最大的区别：**Cookie 要手动管理**。`ApiClient` 会在登录后从响应头 `Set-Cookie` 里提取 `pa_session`，存到 `AppConfig`，之后每次请求自动带上。

---

## 四·五、命令行编译验证（无需开 IDE）

DevEco 自带工具链可直接编译出 HAP，用于快速验证代码：

```bash
APP=~/Applications/DevEco-Studio.app
NODE="$APP/Contents/tools/node/bin/node"
HVIGOR="$APP/Contents/tools/hvigor/bin/hvigorw.js"
cd mobile/harmony
DEVECO_SDK_HOME="$APP/Contents/sdk" "$NODE" "$HVIGOR" \
  --mode module -p product=default assembleHap --no-daemon
```

成功会输出 `BUILD SUCCESSFUL`，产物在 `entry/build/default/outputs/default/entry-default-unsigned.hap`。
未签名的 HAP 不能装真机，真机安装仍需 DevEco 配置自动签名后点运行。

---

## 五、切换 HTTPS（正式使用前必做）

1. 给服务器 `137.74.174.80` 绑一个域名，申请免费证书（Let's Encrypt），用 nginx 反代到 `127.0.0.1:8765`。
2. 把 `AppConfig.serverBase` 改成 `https://你的域名`。
3. 服务端设 `ASSISTANT_WEB_COOKIE_SECURE=true`（Cookie 只在 HTTPS 下携带）。
4. 客户端关掉明文 HTTP：把 `entry/src/main/resources/base/profile/network_config.json` 里的 `cleartext-traffic-permitted` 改成 `false`（或删除 `module.json5` 里的 `metadata.network_security_config`）。

---

## 六、首版范围与后续

- ✅ 首版：对话、事件档案浏览、诗词（每日一首/检索/飞花令/收藏）、登录、服务器地址可配
- ⬜ 第二版：语音输入/朗读、桌面服务卡片、阔折叠/大屏适配
- ⬜ 后续：学英语模块接入（复用同一后端和对话入口）
