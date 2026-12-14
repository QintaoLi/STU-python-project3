# 服务器部署

本地演示继续使用默认设置。以下说明只适用于已有域名和 HTTPS 的服务器。

1. 在部署环境设置 DJANGO_HOST 为单个正式域名，并独立生成至少 50 字符的随机 DJANGO_SECRET_KEY。密钥保存在服务器环境中，各进程共用。设置 DJANGO_SETTINGS_MODULE=Blog.production。
2. 执行 `python manage.py migrate`、`python manage.py collectstatic --noinput` 和 `python manage.py check --deploy`。新站点通过 `python manage.py createsuperuser` 创建管理员。数据库和上传目录需要持久化及定期备份。
3. 用生产 WSGI 服务运行 `Blog.wsgi:application`，前置服务器负责 HTTPS 和 /static/ 到 staticfiles/ 的映射。不要把 media/ 设为公开目录，文章图片由 Django 检查访问权限。仅当可信代理会覆盖外部传入的 X-Forwarded-Proto 且应用只接受该代理的连接时，才启用 DJANGO_TRUST_PROXY=1。
4. 默认启用一小时 HSTS。部署检查会提醒未覆盖全部子域、未启用浏览器预加载。待确认所有子域都能长期使用 HTTPS 后再评估这两项。
5. 可通过 /robots.txt 和 /sitemap.xml 核对搜索引擎入口。站点地图只列出公开页面和已发布文章。公开文章的 Markdown 渲染结果在进程内缓存 15 分钟，正文或图片变动即更换缓存键，编辑预览和私密草稿跳过缓存。
