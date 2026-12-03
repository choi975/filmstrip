<img src="assets/filmstrip.png" width="96" align="right" alt="Filmstrip 图标">

# Filmstrip

极简 Windows 全屏图片轮播工具，用来快速筛图。

拖入一个文件夹或几张图片即可开始全屏播放。默认 3 秒切换，支持修改间隔、按名称或拍摄时间排序、删除当前图片，以及用 `Ctrl+←` 撤销误删。

[下载 Windows 版](https://github.com/choi975/filmstrip/releases/latest)

> 程序目前未做代码签名。若 Windows SmartScreen 提示“已保护你的电脑”，点击“更多信息”，再选择“仍要运行”。

## 功能

- 拖入图片或文件夹，立即进入全屏播放
- 自动切换，默认 3 秒，支持 0.5 到 60 秒
- 按文件名自然排序，或按 EXIF 拍摄时间排序
- 按 `A`–`Z` 给图片打标记，结束播放时自动按标记改名
- `Delete` 删除当前图片，自动显示下一张
- `Ctrl+←` 恢复最近删除的图片并跳回
- 当前批次支持连续撤销多次
- 文件夹只读取当前层，避免误加载整个图库
- 预加载下一张，减少大图切换等待
- 自动隐藏底部控制栏和鼠标指针

## 快捷键

| 按键 | 操作 |
| --- | --- |
| `←` / `→` | 上一张 / 下一张 |
| `A`–`Z` | 给当前图片打字母标记 |
| `Delete` | 删除当前图片 |
| `Ctrl+←` | 撤销删除并跳回该图片 |
| `Space` | 暂停 / 继续自动切换 |
| `↑` / `↓` | 间隔增加 / 减少 0.5 秒 |
| `F2` | 打开间隔设置 |
| `F6` | 切换排序方式 |
| `F11` | 切换全屏 |
| `Esc` | 退出全屏；窗口模式下关闭 |

底部控制栏支持鼠标点击，鼠标静止约 2 秒后自动隐藏。

## 字母标记与自动改名

播放时按 `A`–`Z` 给当前图片打标记。再次按同一个字母会取消标记，按另一个字母会替换原标记。一张图片保留一个字母。

退出全屏、关闭软件或切换到另一批图片时，程序会自动把有标记的图片改为 `a(1)`、`a(2)`、`c(1)` 这样的名称。编号按本次播放顺序分配，统一使用小写字母和半角括号，扩展名保持不变。

如果目录中已有 `a(1)`、`a(2)`，新图片会从 `a(3)` 开始编号。程序会检查同字母的现有名称并自动顺延，避免覆盖文件；未标记的图片保持原文件名。

## 删除与撤销

按 `Delete` 时，图片会先移动到原目录下的隐藏文件夹 `.filmstrip_trash`，软件内立即消失。此时按 `Ctrl+←` 可以随时恢复。

关闭软件时，所有未撤销的删除会统一送入 Windows 回收站。程序异常退出后，下次启动会自动完成这一步，文件仍可从回收站找回。

## 支持格式

`JPG`、`JPEG`、`JFIF`、`PNG`、`WebP`、`BMP`、`TIFF`、`GIF`、`ICO`。

动画 GIF 显示首帧。HEIC 和相机 RAW 不在当前范围内。

## 开发与构建

环境：Windows 10/11、Python 3.14。

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install --index-url https://pypi.org/simple -r requirements.txt
.\build.ps1
```

生成文件：`dist\Filmstrip.exe`。

运行测试：

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## 项目结构

```text
filmstrip/
  app.py          # 全屏界面与交互
  core.py         # 图片扫描、排序、临时回收区
  win32.py        # DPI、隐藏文件、深色标题栏
main.py           # 程序入口
assets/           # 图标与版本信息
tests/            # 核心逻辑测试
tools/            # 图标、示例图和 UI 冒烟脚本
```
