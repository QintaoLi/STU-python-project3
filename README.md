# 成长纪行

用 Django 搭建的个人博客，支持发布 Markdown 文章、展示个人项目和记录成长轨迹。

## 项目特色

- **技术笔记写作**　编辑时可实时预览数学公式、代码高亮和图文排版。
- **图文一键导入**　将 Markdown 文件和配图打包成 ZIP 导入，图片会按正文中的引用位置显示，GIF 动图也能保留动画效果。
- **草稿与发布管理**　写作时自动保存文字，支持定时发布、查看历史版本和从回收站恢复文章。
- **公开阅读与作者权限**　访客无需登录即可阅读公开文章。只有作者可以编辑文章，其他用户直接访问编辑地址也会被拒绝。
- **项目与成长记录**　在独立页面展示项目简介和访问链接，按时间记录竞赛、荣誉与学习经历。

## 第一次运行

请先安装 Python 3.13。以下以 Windows 为例，在包含 `manage.py` 的文件夹中打开 PowerShell。

### 1. 安装依赖并初始化数据库

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
```

### 2. 创建自己的管理员账号

```powershell
.\.venv\Scripts\python.exe manage.py createsuperuser
```

按提示输入自选的用户名，邮箱可留空。随后输入两次密码，输入时终端不会显示字符。

### 3. 启动博客

双击 `start_blog.cmd`，浏览器会自动打开 [博客首页](http://127.0.0.1:8000/)。运行期间保留终端窗口，按 `Ctrl+C` 停止服务。

**下次启动只需双击 `start_blog.cmd`，无需重复安装或创建账号。**

## 发布第一篇文章

1. 点击首页右上角的「登录」，使用刚创建的账号登录。
2. 点击「写文章」，填写标题和正文。已有笔记可通过「导入 Markdown / ZIP」上传。
3. 点击「发布」，在详情页查看文章。退出登录后，仍可在首页阅读公开文章。

要修改博客的个人信息，登录后进入「管理中心」→「网站设置」。

## 常用操作

- **添加普通用户**　用管理员账号打开 [Django 后台的用户列表](http://127.0.0.1:8000/admin/auth/user/)，点击「增加用户」，自行填写用户名和密码并保存。
- **重置密码**　运行 `.\.venv\Scripts\python.exe manage.py changepassword 用户名`，将「用户名」换成实际账号名。
- **运行测试**　运行 `.\.venv\Scripts\python.exe manage.py test blogs`。测试使用独立数据库。
- **部署到服务器**　参见[部署说明](docs/deployment.md)。

<details>
<summary>macOS / Linux 启动方法</summary>

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

打开 [博客首页](http://127.0.0.1:8000/)。下次只需在项目目录运行 `.venv/bin/python manage.py runserver`。

</details>

## 主要依赖

Mistune 解析 Markdown，Pygments 提供代码高亮，Pillow 处理上传的图片。数学公式由 KaTeX 0.16.22 渲染，其脚本、样式、字体和 MIT 许可均保存在 `blogs/static/blogs/katex/`，无需在线加载。
