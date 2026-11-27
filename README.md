# Minecraft2Shell Guard

针对 Minecraft2Shell 字体攻击链的 **Minecraft Java 客户端缓解模组**，支持 Fabric、Forge 与 NeoForge，三个加载器共用同一个 JAR。

> 本项目不是 Mojang 官方修复，也不是所有资源包漏洞的通用防护。已验证范围见下表；不保证未知未来版本或完整整合包兼容性。

## 下载与安装

从 **[Releases](https://github.com/yuuka0desu/minecraft2shell-guard/releases/latest)** 下载 `minecraft2shell-guard-1.0.0.jar`，放入当前客户端实例的 `mods` 文件夹，然后启动游戏。

- 仅客户端需要安装，服务端无需安装。
- 不依赖 Fabric API。
- 1.21.x 使用 Java 21；26.x 请使用游戏要求的 Java 版本，实测 26.3 使用 Java 25。
- 不建议与其他修改 FreeType 的同类防护模组叠加，以免发生注入冲突。
- 发布页同时提供完整源码 ZIP、JAR 的 SHA-256 校验文件、测试报告与来源记录。

## 漏洞与防护原理

公开的 [Minecraft2Shell 披露](https://github.com/bikini/minecraft2shell) 展示了通过服务器资源包中的特制 TrueType 字体，在特定 Windows 客户端构建上触发原生代码执行的攻击链。恶意字体通过 FreeType 的 hinting 字节码解释器进入漏洞路径。

本模组不使用字体哈希黑名单，也不依赖识别某个已知攻击样本，而是在受保护的字体加载入口修改加载标志：

```text
(flags | FT_LOAD_NO_HINTING | FT_LOAD_NO_AUTOHINT) & ~FT_LOAD_FORCE_AUTOHINT
```

- **Fabric：** 在 LWJGL FreeType Java 包装层处理字形、字符、advance 和相关字体缓存入口。
- **Forge / NeoForge：** 在 Minecraft 的 `TrueTypeGlyphProvider` 与 `NativeImage` 中修改字体加载调用参数，覆盖游戏自身的字形度量与栅格化路径。
- 已知关键目标或调用签名不匹配时明确报错，避免在挂钩失败后静默继续使用不受保护的路径。

### 显示效果

禁用 hinting 后，部分 TrueType 字体的小字号显示可能稍微变柔，度量或字形对齐也可能与原版不同。位图字体不走这条 TrueType hinting 路径。

## 兼容性与验证范围

当前元数据接受 **1.21–1.21.11** 和 **26.1–26.3** 两个正式版区间，不包含尚未验证的后续版本。仅存在相应加载器的组合才有实际使用意义。

### Windows 客户端冒烟验证

以下组合确认了客户端启动、可信本地 Arial 字体资源包加载，以及防护路径实际执行：

| 加载器 | 实测游戏版本 | 实测加载器版本 |
| --- | --- | --- |
| Fabric | 1.21.1、1.21.11、26.3 | 0.20.1 |
| Forge | 1.21.1 | 52.1.2 |
| Forge | 1.21.11 | 61.0.0 |
| NeoForge | 1.21.1 | 21.1.268 |
| NeoForge | 1.21.11 | 21.11.48 |
| NeoForge | 26.3 | 26.3.0.118 |

测试在独立 Windows 窗口站中进行，不向用户主桌面投递键鼠输入。1.21.x 留有游戏内 F2 截图；26.3 的隔离消息输入未取得 F2 截图，采用运行时挂钩执行标记作为证据。

**没有运行恶意字体或攻击 PoC。** 正常字体冒烟通过不等同于完整利用链实测拦截成功，也不能证明全部原生字体解析路径安全。

### 静态检查与单元测试

- 17 个正式版本的官方客户端字节码检查通过：1.21、1.21.1–1.21.11、26.1、26.1.1、26.1.2、26.2、26.3。
- 枚举相关 FreeType 调用并验证参数改写后的字节码；这不等同于每个版本、每个加载器均已实机测试。
- 7 项单元测试通过，包含 65,536 种低位加载标志组合、幂等性、原标志保留、未知签名报错与改写代码执行检查。
- 实际下载的 LWJGL 3.3.3 和 Mojang 重打包的 3.4.3 FreeType Java 绑定各检查了 8 个入口。

详细结果见发布页的 `test-report.json`，静态检查记录见仓库中的 [`compatibility-report.json`](compatibility-report.json)。

## 如何确认生效

启动诊断中可能出现：

```text
[m2sguard] configuring ... guard; native hinting disabled. This message alone does not prove activation.
[m2sguard] installed ... checked font hooks in ...
```

第一条只说明开始配置，**不能独立证明防护已生效**。实际经过受保护的字体加载路径时，会出现：

```text
[m2sguard] protected font path executed: ...
```

上述消息输出到标准错误流，能否出现在 `latest.log` 中取决于加载器与启动器的日志捕获方式。测试还读取了对应的 JVM 系统属性执行标记。不使用 TrueType 字体时，某些字体路径可能不会触发执行日志。

这些是防护运行诊断，**不是“发现恶意资源包”的警告**。

## 官方依赖状态与安全边界

以本项目取证时下载的官方 Windows x64 DLL 为准，直接调用 `FT_Library_Version` 测得：

| 游戏版本 | 下载到的 FreeType |
| --- | --- |
| 1.21.1、1.21.11 | 2.13.2 |
| 26.3 | 2.15.0 |

Mojang 的新版依赖清单存在带 `mojang-2.15.0` 后缀的重打包库。因此，不能仅凭旧披露或 LWJGL 的表面版本号判断当前官方客户端是否仍使用旧库。旧缓存、离线整合包或固定依赖可能与最新官方清单不同。测量记录见 [`native-versions.json`](native-versions.json)。

请注意：

- 本模组只缓解字体 hinting 指令执行攻击链，不会修复全部 FreeType 字体解析器问题。
- 不防护 PNG 解码器、shader、恶意模组或其他独立攻击面。
- Forge / NeoForge 的游戏调用点防护不保证覆盖其他模组直接调用 FreeType 的路径。
- 其他模组、原生调用、加载器变化或注入冲突可能改变覆盖范围。
- 优先使用官方更新与可信资源包；对不可信服务器的资源包请求，拒绝加载仍是重要措施。

## 从源码构建

安装 JDK 21 和 Maven，在项目根目录执行：

```bash
mvn package
```

产物为：

```text
target/minecraft2shell-guard-1.0.0.jar
```

单独运行单元测试：

```bash
mvn test
```

`tools/` 中包含官方版本收集、字节码检查配套、原生库版本测量、独立客户端准备、窗口站测试与打包脚本。这些是开发取证工具，部分脚本仍包含原测试机的 Windows 绝对路径，需要按自己的环境调整，**不是开箱即用的跨平台测试套件**。普通 Maven 编译和单元测试不需要这些客户端实例。

源码 ZIP 不包含 Minecraft 客户端二进制、Windows Arial 字体、游戏账号凭据或测试实例缓存。

## 来源

- 原始披露：[bikini/minecraft2shell](https://github.com/bikini/minecraft2shell)
- 设计参考：[aprilivy/HintFix](https://github.com/aprilivy/HintFix)、[sunrisemc-tw/minecraft2shell-fix](https://github.com/sunrisemc-tw/minecraft2shell-fix)
- 官方依赖信息：[Mojang 版本清单](https://piston-meta.mojang.com/mc/game/version_manifest_v2.json)

参考提交与使用范围见 [`source-lock.json`](source-lock.json)。防护实现独立编写；本项目没有运行或再分发公开攻击载荷。

## 许可证

本项目采用 **GNU Affero General Public License v3.0 only（AGPL-3.0-only）**，完整条款见 [`LICENSE`](LICENSE)。发布的 JAR 也包含许可证全文。

软件按现状提供，不附带任何担保。使用、修改和分发时请遵守许可证；对应源码可从本仓库及发布页免费获取。
