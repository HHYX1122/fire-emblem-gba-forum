#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
火焰纹章论坛 - GBA Fire Emblem Fan Forum
主应用文件
"""

import os
import sqlite3
import hashlib
import time
from datetime import datetime, timezone
from functools import wraps
from flask import (Flask, render_template, request, redirect, url_for,
                   session, flash, jsonify, abort, g)
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = 'fe_forum_secret_key_2024_gba_fire_emblem'
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024  # 50MB max upload
app.config['UPLOAD_FOLDER'] = os.path.join(os.path.dirname(__file__), 'uploads')

DB_PATH = os.path.join(os.path.dirname(__file__), 'forum.db')

ALLOWED_IMAGE_EXT = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
ALLOWED_SAVE_EXT = {'sav', 'sa1', 'sa2', 'sa3', 'srm', 'zip', 'rar', '7z', 'gba', 'rom'}
ALLOWED_RESOURCE_EXT = {'zip', 'rar', '7z', 'pdf', 'png', 'jpg', 'gif', 'txt', 'md', 'gba', 'rom', 'ips', 'ups'}

# ─── 数据库 ────────────────────────────────────────────────────

def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

@app.teardown_appcontext
def close_db(e=None):
    db = g.pop('db', None)
    if db is not None:
        db.close()

def init_db():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            avatar TEXT DEFAULT 'default.png',
            bio TEXT DEFAULT '',
            role TEXT DEFAULT 'user',
            is_banned INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            post_count INTEGER DEFAULT 0,
            favorite_game TEXT DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            slug TEXT UNIQUE NOT NULL,
            description TEXT DEFAULT '',
            icon TEXT DEFAULT '🎮',
            color TEXT DEFAULT '#dc2626',
            sort_order INTEGER DEFAULT 0,
            post_count INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            category_id INTEGER NOT NULL,
            author_id INTEGER NOT NULL,
            is_pinned INTEGER DEFAULT 0,
            is_locked INTEGER DEFAULT 0,
            is_hidden INTEGER DEFAULT 0,
            view_count INTEGER DEFAULT 0,
            comment_count INTEGER DEFAULT 0,
            like_count INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            attachment_name TEXT DEFAULT '',
            attachment_path TEXT DEFAULT '',
            attachment_type TEXT DEFAULT '',
            tags TEXT DEFAULT '',
            FOREIGN KEY (category_id) REFERENCES categories(id),
            FOREIGN KEY (author_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL,
            author_id INTEGER NOT NULL,
            content TEXT NOT NULL,
            parent_id INTEGER DEFAULT NULL,
            like_count INTEGER DEFAULT 0,
            is_hidden INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (post_id) REFERENCES posts(id),
            FOREIGN KEY (author_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS likes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            target_type TEXT NOT NULL,
            target_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, target_type, target_id)
        );

        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            type TEXT NOT NULL,
            message TEXT NOT NULL,
            link TEXT DEFAULT '',
            is_read INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS site_stats (
            id INTEGER PRIMARY KEY,
            total_users INTEGER DEFAULT 0,
            total_posts INTEGER DEFAULT 0,
            total_comments INTEGER DEFAULT 0
        );

        INSERT OR IGNORE INTO site_stats (id) VALUES (1);
    """)
    db.commit()
    _seed_data(db)
    db.close()

def _seed_data(db):
    """初始化示例数据"""
    # 检查是否已有数据
    if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] > 0:
        return

    # 创建管理员账户
    admin_hash = hash_password('admin123')
    db.execute("""INSERT INTO users (username, email, password_hash, role, bio, favorite_game)
                  VALUES (?, ?, ?, 'admin', '论坛管理员，火焰纹章系列资深玩家', '烈火之剑')""",
               ('admin', 'admin@fe-forum.com', admin_hash))

    # 创建示例用户
    users_data = [
        ('艾里克', 'eirika@fe.com', hash_password('123456'), '圣石之战的女主角扮演者，专攻战略分析', '圣魔之光石'),
        ('罗伊', 'roy@fe.com', hash_password('123456'), '封印之剑爱好者，热爱同人创作', '封印之剑'),
        ('赫克托', 'hector@fe.com', hash_password('123456'), '烈火之剑资深玩家，喜欢收集游戏存档', '烈火之剑'),
        ('琳达', 'lyndis@fe.com', hash_password('123456'), '平原之民的后裔，弓骑兵战术研究者', '烈火之剑'),
    ]
    for udata in users_data:
        db.execute("""INSERT INTO users (username, email, password_hash, bio, favorite_game)
                      VALUES (?, ?, ?, ?, ?)""", udata)

    # 创建分类
    categories = [
        ('攻略与战略', 'guides', '各章节通关攻略、角色培养、战术分析', '📖', '#2563eb', 1),
        ('游戏存档', 'saves', '分享你的游戏存档，包括全收集、速通、无损存档等', '💾', '#7c3aed', 2),
        ('游戏资源', 'resources', '原版ROM、汉化补丁、音乐音效、CG图集等资源分享', '🎮', '#dc2626', 3),
        ('同人创作', 'fanworks', '同人游戏、MOD、同人小说、同人画作等创作分享', '🎨', '#059669', 4),
        ('综合讨论', 'general', '角色讨论、剧情分析、系列历史、玩家闲聊', '💬', '#d97706', 5),
        ('新手入门', 'newbie', '新手教程、常见问题解答、游戏入门指南', '🌟', '#0891b2', 6),
    ]
    for cat in categories:
        db.execute("""INSERT INTO categories (name, slug, description, icon, color, sort_order)
                      VALUES (?, ?, ?, ?, ?, ?)""", cat)

    # 创建示例帖子
    posts_data = [
        (1, 2, '【烈火之剑】埃利伍德线完美速通攻略（HHM难度）',
         '''## 前言

本攻略面向希望挑战烈火之剑HHM（赫克托之路Hard Mode）的玩家，将带领大家完成无损失通关。

## 核心角色配置

### 推荐培养角色
- **马修（小偷）**：必须培养，用于获取宝箱和盗取敌方装备
- **帕斯**：物理主力，成长率极佳
- **厄文特（塞尔卡）**：魔法主力，天马骑士二转后移动力极强
- **哈斯**：斧系武将，前期坦克

## 第一章：战略要点
地图是小型地图，利用马修盗取右侧宝箱的**银之斧**……

## 装备强化建议
优先强化马修的锁技能，确保每张地图的宝箱全部打开。

> 注意：HHM模式下敌方会更频繁地使用强力武器，注意血量管理！

[继续更新中...]''',
         1, 1, 0, 'gba,烈火之剑,攻略,速通'),
        (1, 3, '【圣魔之光石】艾里克+艾弗利特双主角完整攻略',
         '''## 圣魔之光石完整图文攻略

《圣魔之光石》是GBA火焰纹章的第二作，也是系列中难度较为亲民的一作。

### 剧情简介
故事发生在格拉德大陆，双主角艾里克和艾弗利特兄妹二人联手对抗复活的Demon King……

## 角色评级（S/A/B/C/D）

| 角色 | 职业 | 评级 | 理由 |
|------|------|------|------|
| 艾里克 | 神圣骑士 | S | 双主角之一，成长全面 |
| 科姆 | 骑兵 | A | 早期加入，骑士剑使用者 |
| 多瑟 | 召唤师 | S | 召唤怪物机制强大 |
| 莱斯 | 弓手 | B | 后期转职为弓骑兵很有用 |

## 完美收关建议
- 必须保住全员存活
- 地图宝箱全部开启
- 支援系统完成主要配对''',
         1, 1, 0, 'gba,圣魔之光石,攻略,完整攻略'),
        (2, 4, '【存档分享】烈火之剑全角色S级存档（无金手指）',
         '''## 存档说明

这是我用了3个月时间肝出来的烈火之剑全角色S级（Hector Hard Mode完美通关）存档。

### 存档特点
- ✅ 全角色存活
- ✅ 所有角色满级（20/20）
- ✅ 所有宝箱全部开启
- ✅ 全武器图鉴完成
- ✅ 所有支援对话触发

### 使用说明
1. 将 `.sav` 文件放入模拟器的存档目录
2. 推荐使用 mGBA 0.9.3 或更高版本
3. 进入游戏后选择继续游戏

### 截图预览
（存档文件已附在下方）

如有问题请在评论区回复！''',
         2, 4, 0, '存档,烈火之剑,全收集'),
        (2, 2, '【圣魔之光石】地下城全制霸存档 + 所有初始状态',
         '''## 地下城全制霸存档

圣魔之光石的地下城（Ruins）系统是游戏的独特亮点，这个存档达成了：

### 达成内容
- 全10个地下城清空
- Skirmish系统全地图制霸  
- 所有神器收集完毕：
  - 阿摩西斯之刃
  - 阿吉尼斯之矛
  - 温特之斧
  - ……等全部8件神器

### 兼容性
测试于 mGBA、VisualBoyAdvance-M 1.8.0''',
         2, 2, 1, '存档,圣魔之光石,地下城'),
        (3, 5, '【资源整合】GBA火焰纹章系列汉化补丁合集 2024更新版',
         '''## 汉化补丁合集

收录GBA平台三部火焰纹章的最新汉化版本。

### 封印之剑（FE6）
- **汉化组**：FE中文组
- **版本**：v2.1
- **完成度**：100%（剧情+菜单+系统）
- **格式**：IPS/UPS补丁

### 烈火之剑（FE7）
- **汉化组**：FE中文组 & 天幻汉化组
- **版本**：v3.0 完整版
- **完成度**：100%
- **特色**：保留了所有语音字幕

### 圣魔之光石（FE8）
- **汉化组**：多组合作
- **版本**：v2.5
- **完成度**：100%

## 打补丁方法
使用 Lunar IPS 或 NUPS 工具进行补丁应用。

> ⚠️ 请自行准备正版ROM，本帖不提供ROM文件下载。''',
         3, 3, 1, '资源,汉化,补丁'),
        (4, 5, '【同人游戏】《火焰纹章：黎明之声》 - GBA同人作品发布',
         '''## 《火焰纹章：黎明之声》

这是我和朋友花了两年时间制作的GBA火焰纹章同人游戏，使用FEBuilder工具制作。

### 游戏特色
- 全新原创剧情，发生在Magvel大陆北方的未知国度
- 原创角色设计（约30名可使用角色）
- 重新设计的地图（约20章）
- 新增职业：**冰魔法师**、**海盗船长**
- 部分角色有专属战斗动画（像素艺术绘制）

### 制作团队
- 剧情+策划：本人
- 地图设计：罗伊（论坛用户）
- 像素动画：自由贡献者

### 下载说明
文件为 `.gba` 格式，直接用模拟器打开即可。
当前版本：v0.8 Beta

**已知BUG**：第15章的剧情触发有时不稳定，正在修复中。

欢迎玩家反馈！''',
         4, 3, 0, '同人游戏,FEBuilder,原创'),
        (5, 2, '【讨论】你最喜欢的GBA火焰纹章角色是谁？',
         '''## 每个人心中都有一个最爱的角色！

GBA三部曲给我们带来了太多经典角色，想问问大家：

**你最喜欢哪位角色？为什么？**

---

### 我的答案：马修（Matthew）

理由：
1. 作为小偷/刺客，独特的职业定位
2. 跟盖伊的对手戏很搞笑
3. 背后的隐藏剧情（瑟拉之死）令人动容
4. 战术价值极高，每局必带

说说你们的！👇''',
         5, 1, 0, '讨论,角色,最爱'),
        (6, 2, '新手必看：模拟器选择与游戏配置指南',
         '''## GBA模拟器完全指南

欢迎来到火焰纹章的世界！对于刚入坑的玩家，这里是最全面的入门指南。

## 推荐模拟器

### mGBA（最推荐）
- **平台**：Windows/Mac/Linux/Android
- **优点**：精准度最高、bug最少、支持存档转换
- **下载**：mgba.io

### VisualBoyAdvance-M
- **平台**：Windows/Mac
- **优点**：老牌模拟器，兼容性好
- **缺点**：部分游戏有音频bug

## GBA火焰纹章入门顺序推荐

1. **圣魔之光石（FE8）** - 难度最低，适合入门
2. **烈火之剑（FE7）** - 有教程章节，剧情优秀
3. **封印之剑（FE6）** - 难度最高，建议最后玩

## 基本操作提示
- 善用S/L（存读档）功能，但尽量少依赖，会影响乐趣
- 注意人物的成长率，这决定了谁值得重点培养
- SRPG的核心是"永久死亡"，珍惜每一位角色！''',
         6, 1, 1, '新手,入门,模拟器'),
    ]

    for pd in posts_data:
        db.execute("""INSERT INTO posts (category_id, author_id, title, content, is_pinned, tags)
                      VALUES (?, ?, ?, ?, ?, ?)""",
                   (pd[0], pd[1], pd[2], pd[3], pd[4], pd[5]))

    # 添加示例评论
    comments_data = [
        (1, 3, '这个攻略写得很详细！请问HHM下第20章的配置是什么？'),
        (1, 4, '感谢分享！帕斯确实很强，我也是每局必带。'),
        (1, 2, '赞同！另外推荐萨莲，二转骑士剑杀伤力很高。'),
        (2, 5, '这个存档太强了，感谢分享！mGBA可以直接用吗？'),
        (2, 4, '完美存档！问一下支援对话是怎么刷的？'),
        (3, 2, '资源收集得很全，汉化补丁的翻译质量怎么样？'),
        (3, 5, '天幻汉化的FE7翻译真的很好，角色名字的翻译很贴切！'),
        (4, 3, '同人游戏！！一定要试试，支持国内同人创作！'),
        (4, 4, '已下载，玩了前5章，地图设计很用心，剧情也有意思！'),
        (5, 3, '我最爱赫克托！手斧乱飞，帅死了。'),
        (5, 4, '爱瑟尔！天马骑士转为法师的设定太特别了。'),
        (6, 5, '新手表示非常有用！按顺序玩，现在在玩FE8，很上瘾！'),
    ]
    for cd in comments_data:
        db.execute("""INSERT INTO comments (post_id, author_id, content) VALUES (?, ?, ?)""", cd)

    # 更新计数
    db.execute("UPDATE posts SET comment_count = (SELECT COUNT(*) FROM comments WHERE post_id = posts.id)")
    db.execute("UPDATE categories SET post_count = (SELECT COUNT(*) FROM posts WHERE category_id = categories.id)")
    db.execute("""UPDATE site_stats SET
                  total_users = (SELECT COUNT(*) FROM users),
                  total_posts = (SELECT COUNT(*) FROM posts),
                  total_comments = (SELECT COUNT(*) FROM comments)
                  WHERE id = 1""")
    db.execute("UPDATE users SET post_count = (SELECT COUNT(*) FROM posts WHERE author_id = users.id)")
    db.commit()


# ─── 工具函数 ─────────────────────────────────────────────────

def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def allowed_file(filename, allowed_ext):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in allowed_ext

def current_user():
    if 'user_id' in session:
        db = get_db()
        return db.execute("SELECT * FROM users WHERE id = ?", (session['user_id'],)).fetchone()
    return None

def format_datetime(dt_str):
    if not dt_str:
        return ''
    try:
        dt = datetime.fromisoformat(str(dt_str))
        now = datetime.now()
        diff = now - dt
        if diff.days == 0:
            if diff.seconds < 60:
                return '刚刚'
            elif diff.seconds < 3600:
                return f'{diff.seconds // 60}分钟前'
            else:
                return f'{diff.seconds // 3600}小时前'
        elif diff.days == 1:
            return '昨天'
        elif diff.days < 30:
            return f'{diff.days}天前'
        else:
            return dt.strftime('%Y年%m月%d日')
    except:
        return str(dt_str)

app.jinja_env.filters['timeago'] = format_datetime
app.jinja_env.filters['datefmt'] = lambda x: datetime.fromisoformat(str(x)).strftime('%Y-%m-%d %H:%M') if x else ''
app.jinja_env.globals['enumerate'] = enumerate

# ─── 权限装饰器 ───────────────────────────────────────────────

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash('请先登录', 'warning')
            return redirect(url_for('login', next=request.url))
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        user = current_user()
        if not user or user['role'] != 'admin':
            abort(403)
        return f(*args, **kwargs)
    return decorated

# ─── 首页 ─────────────────────────────────────────────────────

@app.route('/')
def index():
    db = get_db()
    user = current_user()

    # 获取分类
    categories = db.execute(
        "SELECT * FROM categories ORDER BY sort_order"
    ).fetchall()

    # 最新帖子
    recent_posts = db.execute("""
        SELECT p.*, u.username, u.avatar, c.name as cat_name, c.color as cat_color, c.icon as cat_icon
        FROM posts p
        JOIN users u ON p.author_id = u.id
        JOIN categories c ON p.category_id = c.id
        WHERE p.is_hidden = 0
        ORDER BY p.created_at DESC
        LIMIT 10
    """).fetchall()

    # 置顶帖子
    pinned_posts = db.execute("""
        SELECT p.*, u.username, c.name as cat_name, c.color as cat_color
        FROM posts p
        JOIN users u ON p.author_id = u.id
        JOIN categories c ON p.category_id = c.id
        WHERE p.is_pinned = 1 AND p.is_hidden = 0
        ORDER BY p.created_at DESC
    """).fetchall()

    # 热门帖子
    hot_posts = db.execute("""
        SELECT p.*, u.username, c.name as cat_name
        FROM posts p
        JOIN users u ON p.author_id = u.id
        JOIN categories c ON p.category_id = c.id
        WHERE p.is_hidden = 0
        ORDER BY (p.view_count + p.like_count * 5 + p.comment_count * 3) DESC
        LIMIT 5
    """).fetchall()

    # 活跃用户
    active_users = db.execute("""
        SELECT * FROM users ORDER BY post_count DESC LIMIT 6
    """).fetchall()

    # 统计数据
    stats = db.execute("SELECT * FROM site_stats WHERE id = 1").fetchone()

    return render_template('index.html',
                           user=user,
                           categories=categories,
                           recent_posts=recent_posts,
                           pinned_posts=pinned_posts,
                           hot_posts=hot_posts,
                           active_users=active_users,
                           stats=stats)

# ─── 分类页 ───────────────────────────────────────────────────

@app.route('/category/<slug>')
def category(slug):
    db = get_db()
    user = current_user()
    cat = db.execute("SELECT * FROM categories WHERE slug = ?", (slug,)).fetchone()
    if not cat:
        abort(404)

    page = request.args.get('page', 1, type=int)
    per_page = 15
    offset = (page - 1) * per_page

    total = db.execute(
        "SELECT COUNT(*) FROM posts WHERE category_id = ? AND is_hidden = 0", (cat['id'],)
    ).fetchone()[0]

    posts = db.execute("""
        SELECT p.*, u.username, u.avatar
        FROM posts p
        JOIN users u ON p.author_id = u.id
        WHERE p.category_id = ? AND p.is_hidden = 0
        ORDER BY p.is_pinned DESC, p.created_at DESC
        LIMIT ? OFFSET ?
    """, (cat['id'], per_page, offset)).fetchall()

    total_pages = (total + per_page - 1) // per_page
    return render_template('category.html',
                           user=user, cat=cat, posts=posts,
                           page=page, total_pages=total_pages, total=total)

# ─── 帖子详情 ─────────────────────────────────────────────────

@app.route('/post/<int:post_id>')
def post_detail(post_id):
    db = get_db()
    user = current_user()

    post = db.execute("""
        SELECT p.*, u.username, u.avatar, u.bio, u.role, u.post_count, u.favorite_game,
               c.name as cat_name, c.slug as cat_slug, c.color as cat_color
        FROM posts p
        JOIN users u ON p.author_id = u.id
        JOIN categories c ON p.category_id = c.id
        WHERE p.id = ? AND (p.is_hidden = 0 OR ? = 'admin')
    """, (post_id, user['role'] if user else '')).fetchone()

    if not post:
        abort(404)

    # 增加浏览量
    db.execute("UPDATE posts SET view_count = view_count + 1 WHERE id = ?", (post_id,))
    db.commit()

    # 获取评论
    comments = db.execute("""
        SELECT c.*, u.username, u.avatar, u.role
        FROM comments c
        JOIN users u ON c.author_id = u.id
        WHERE c.post_id = ? AND c.is_hidden = 0
        ORDER BY c.created_at ASC
    """, (post_id,)).fetchall()

    # 用户是否点赞
    user_liked_post = False
    if user:
        user_liked_post = db.execute(
            "SELECT 1 FROM likes WHERE user_id = ? AND target_type = 'post' AND target_id = ?",
            (user['id'], post_id)
        ).fetchone() is not None

    # 相关帖子
    related_posts = db.execute("""
        SELECT p.*, u.username
        FROM posts p JOIN users u ON p.author_id = u.id
        WHERE p.category_id = ? AND p.id != ? AND p.is_hidden = 0
        ORDER BY RANDOM() LIMIT 4
    """, (post['category_id'], post_id)).fetchall()

    return render_template('post_detail.html',
                           user=user, post=post, comments=comments,
                           user_liked_post=user_liked_post,
                           related_posts=related_posts)

# ─── 发帖 ─────────────────────────────────────────────────────

@app.route('/post/new', methods=['GET', 'POST'])
@login_required
def new_post():
    db = get_db()
    user = current_user()
    categories = db.execute("SELECT * FROM categories ORDER BY sort_order").fetchall()

    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        content = request.form.get('content', '').strip()
        category_id = request.form.get('category_id', type=int)
        tags = request.form.get('tags', '').strip()

        if not title or len(title) < 3:
            flash('标题至少需要3个字符', 'error')
            return render_template('new_post.html', user=user, categories=categories)
        if not content or len(content) < 10:
            flash('内容至少需要10个字符', 'error')
            return render_template('new_post.html', user=user, categories=categories)
        if not category_id:
            flash('请选择分类', 'error')
            return render_template('new_post.html', user=user, categories=categories)

        # 处理附件上传
        attachment_name = ''
        attachment_path = ''
        attachment_type = ''
        file = request.files.get('attachment')
        if file and file.filename:
            ext = file.filename.rsplit('.', 1)[-1].lower()
            if ext in ALLOWED_IMAGE_EXT:
                attachment_type = 'image'
            elif ext in ALLOWED_SAVE_EXT:
                attachment_type = 'save'
            elif ext in ALLOWED_RESOURCE_EXT:
                attachment_type = 'resource'

            if attachment_type:
                safe_name = secure_filename(file.filename)
                ts = str(int(time.time()))
                filename = f"{ts}_{safe_name}"
                save_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                file.save(save_path)
                attachment_name = safe_name
                attachment_path = filename

        cursor = db.execute("""
            INSERT INTO posts (title, content, category_id, author_id, tags,
                               attachment_name, attachment_path, attachment_type)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (title, content, category_id, user['id'], tags,
              attachment_name, attachment_path, attachment_type))

        post_id = cursor.lastrowid
        db.execute("UPDATE users SET post_count = post_count + 1 WHERE id = ?", (user['id'],))
        db.execute("UPDATE categories SET post_count = post_count + 1 WHERE id = ?", (category_id,))
        db.execute("UPDATE site_stats SET total_posts = total_posts + 1 WHERE id = 1")
        db.commit()
        flash('帖子发布成功！', 'success')
        return redirect(url_for('post_detail', post_id=post_id))

    pre_cat = request.args.get('cat', '')
    return render_template('new_post.html', user=user, categories=categories, pre_cat=pre_cat)

# ─── 评论 ─────────────────────────────────────────────────────

@app.route('/comment/add', methods=['POST'])
@login_required
def add_comment():
    db = get_db()
    user = current_user()
    post_id = request.form.get('post_id', type=int)
    content = request.form.get('content', '').strip()

    if not post_id or not content:
        flash('评论内容不能为空', 'error')
        return redirect(request.referrer or url_for('index'))

    post = db.execute("SELECT * FROM posts WHERE id = ? AND is_hidden = 0", (post_id,)).fetchone()
    if not post:
        abort(404)
    if post['is_locked'] and user['role'] != 'admin':
        flash('该帖子已锁定', 'error')
        return redirect(url_for('post_detail', post_id=post_id))

    db.execute("INSERT INTO comments (post_id, author_id, content) VALUES (?, ?, ?)",
               (post_id, user['id'], content))
    db.execute("UPDATE posts SET comment_count = comment_count + 1 WHERE id = ?", (post_id,))
    db.execute("UPDATE site_stats SET total_comments = total_comments + 1 WHERE id = 1")

    # 通知帖子作者
    if post['author_id'] != user['id']:
        db.execute("""INSERT INTO notifications (user_id, type, message, link)
                      VALUES (?, 'comment', ?, ?)""",
                   (post['author_id'],
                    f'{user["username"]} 回复了你的帖子《{post["title"][:20]}》',
                    url_for('post_detail', post_id=post_id)))

    db.commit()
    flash('评论发布成功！', 'success')
    return redirect(url_for('post_detail', post_id=post_id))

# ─── 点赞 ─────────────────────────────────────────────────────

@app.route('/like', methods=['POST'])
@login_required
def toggle_like():
    db = get_db()
    user = current_user()
    target_type = request.form.get('type')
    target_id = request.form.get('id', type=int)

    if target_type not in ('post', 'comment') or not target_id:
        return jsonify({'error': 'invalid'}), 400

    existing = db.execute(
        "SELECT id FROM likes WHERE user_id = ? AND target_type = ? AND target_id = ?",
        (user['id'], target_type, target_id)
    ).fetchone()

    table = 'posts' if target_type == 'post' else 'comments'
    if existing:
        db.execute("DELETE FROM likes WHERE id = ?", (existing['id'],))
        db.execute(f"UPDATE {table} SET like_count = like_count - 1 WHERE id = ?", (target_id,))
        liked = False
    else:
        db.execute("INSERT INTO likes (user_id, target_type, target_id) VALUES (?, ?, ?)",
                   (user['id'], target_type, target_id))
        db.execute(f"UPDATE {table} SET like_count = like_count + 1 WHERE id = ?", (target_id,))
        liked = True

    count = db.execute(f"SELECT like_count FROM {table} WHERE id = ?", (target_id,)).fetchone()[0]
    db.commit()
    return jsonify({'liked': liked, 'count': count})

# ─── 用户页面 ─────────────────────────────────────────────────

@app.route('/user/<username>')
def user_profile(username):
    db = get_db()
    user = current_user()
    profile_user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    if not profile_user:
        abort(404)

    posts = db.execute("""
        SELECT p.*, c.name as cat_name, c.color as cat_color
        FROM posts p JOIN categories c ON p.category_id = c.id
        WHERE p.author_id = ? AND p.is_hidden = 0
        ORDER BY p.created_at DESC LIMIT 10
    """, (profile_user['id'],)).fetchall()

    comments = db.execute("""
        SELECT cm.*, p.title as post_title
        FROM comments cm JOIN posts p ON cm.post_id = p.id
        WHERE cm.author_id = ? AND cm.is_hidden = 0
        ORDER BY cm.created_at DESC LIMIT 10
    """, (profile_user['id'],)).fetchall()

    return render_template('user_profile.html',
                           user=user, profile_user=profile_user,
                           posts=posts, comments=comments)

@app.route('/settings', methods=['GET', 'POST'])
@login_required
def settings():
    db = get_db()
    user = current_user()

    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'update_profile':
            bio = request.form.get('bio', '').strip()[:200]
            favorite_game = request.form.get('favorite_game', '').strip()
            db.execute("UPDATE users SET bio = ?, favorite_game = ? WHERE id = ?",
                       (bio, favorite_game, user['id']))
            db.commit()
            flash('资料更新成功', 'success')
        elif action == 'change_password':
            old_pw = request.form.get('old_password', '')
            new_pw = request.form.get('new_password', '')
            if hash_password(old_pw) != user['password_hash']:
                flash('原密码错误', 'error')
            elif len(new_pw) < 6:
                flash('新密码至少6位', 'error')
            else:
                db.execute("UPDATE users SET password_hash = ? WHERE id = ?",
                           (hash_password(new_pw), user['id']))
                db.commit()
                flash('密码修改成功', 'success')
        return redirect(url_for('settings'))

    user = current_user()  # 刷新
    notifications = db.execute("""
        SELECT * FROM notifications WHERE user_id = ? ORDER BY created_at DESC LIMIT 20
    """, (user['id'],)).fetchall()
    db.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ?", (user['id'],))
    db.commit()

    return render_template('settings.html', user=user, notifications=notifications)

# ─── 搜索 ─────────────────────────────────────────────────────

@app.route('/search')
def search():
    db = get_db()
    user = current_user()
    q = request.args.get('q', '').strip()
    cat_id = request.args.get('cat', 0, type=int)
    page = request.args.get('page', 1, type=int)
    per_page = 15
    offset = (page - 1) * per_page

    results = []
    total = 0
    if q:
        where = "p.is_hidden = 0 AND (p.title LIKE ? OR p.content LIKE ?)"
        params = [f'%{q}%', f'%{q}%']
        if cat_id:
            where += " AND p.category_id = ?"
            params.append(cat_id)

        total = db.execute(
            f"SELECT COUNT(*) FROM posts p WHERE {where}", params
        ).fetchone()[0]

        results = db.execute(f"""
            SELECT p.*, u.username, c.name as cat_name, c.color as cat_color
            FROM posts p JOIN users u ON p.author_id = u.id
            JOIN categories c ON p.category_id = c.id
            WHERE {where}
            ORDER BY p.created_at DESC LIMIT ? OFFSET ?
        """, params + [per_page, offset]).fetchall()

    categories = db.execute("SELECT * FROM categories ORDER BY sort_order").fetchall()
    total_pages = (total + per_page - 1) // per_page
    return render_template('search.html',
                           user=user, results=results, q=q,
                           categories=categories, cat_id=cat_id,
                           page=page, total_pages=total_pages, total=total)

# ─── 登录/注册 ────────────────────────────────────────────────

@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('index'))
    error = None
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        db = get_db()
        user = db.execute(
            "SELECT * FROM users WHERE username = ? OR email = ?", (username, username)
        ).fetchone()
        if user and user['password_hash'] == hash_password(password):
            if user['is_banned']:
                error = '账号已被封禁，请联系管理员'
            else:
                session['user_id'] = user['id']
                flash(f'欢迎回来，{user["username"]}！', 'success')
                next_url = request.args.get('next')
                return redirect(next_url or url_for('index'))
        else:
            error = '用户名或密码错误'
    return render_template('login.html', error=error)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if 'user_id' in session:
        return redirect(url_for('index'))
    error = None
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        confirm = request.form.get('confirm_password', '')

        if not username or len(username) < 2:
            error = '用户名至少2个字符'
        elif len(username) > 20:
            error = '用户名不超过20个字符'
        elif not email or '@' not in email:
            error = '请输入有效的邮箱地址'
        elif len(password) < 6:
            error = '密码至少6位'
        elif password != confirm:
            error = '两次密码不一致'
        else:
            db = get_db()
            if db.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
                error = '用户名已被使用'
            elif db.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
                error = '邮箱已被注册'
            else:
                db.execute("""INSERT INTO users (username, email, password_hash)
                              VALUES (?, ?, ?)""",
                           (username, email, hash_password(password)))
                db.execute("UPDATE site_stats SET total_users = total_users + 1 WHERE id = 1")
                db.commit()
                new_user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
                session['user_id'] = new_user['id']
                flash(f'注册成功，欢迎加入火焰纹章论坛！', 'success')
                return redirect(url_for('index'))
    return render_template('register.html', error=error)

@app.route('/logout')
def logout():
    session.pop('user_id', None)
    flash('已退出登录', 'info')
    return redirect(url_for('index'))

# ─── 管理员页面 ───────────────────────────────────────────────

@app.route('/admin')
@login_required
@admin_required
def admin_index():
    db = get_db()
    user = current_user()
    stats = db.execute("SELECT * FROM site_stats WHERE id = 1").fetchone()
    recent_users = db.execute(
        "SELECT * FROM users ORDER BY created_at DESC LIMIT 10"
    ).fetchall()
    recent_posts = db.execute("""
        SELECT p.*, u.username FROM posts p JOIN users u ON p.author_id = u.id
        ORDER BY p.created_at DESC LIMIT 10
    """).fetchall()
    reported = db.execute(
        "SELECT * FROM posts WHERE is_hidden = 1 ORDER BY created_at DESC LIMIT 10"
    ).fetchall()
    return render_template('admin/index.html',
                           user=user, stats=stats,
                           recent_users=recent_users,
                           recent_posts=recent_posts,
                           reported=reported)

@app.route('/admin/users')
@login_required
@admin_required
def admin_users():
    db = get_db()
    user = current_user()
    page = request.args.get('page', 1, type=int)
    per_page = 20
    offset = (page - 1) * per_page
    q = request.args.get('q', '')

    if q:
        users = db.execute(
            "SELECT * FROM users WHERE username LIKE ? OR email LIKE ? ORDER BY id LIMIT ? OFFSET ?",
            (f'%{q}%', f'%{q}%', per_page, offset)
        ).fetchall()
        total = db.execute(
            "SELECT COUNT(*) FROM users WHERE username LIKE ? OR email LIKE ?",
            (f'%{q}%', f'%{q}%')
        ).fetchone()[0]
    else:
        users = db.execute(
            "SELECT * FROM users ORDER BY id LIMIT ? OFFSET ?", (per_page, offset)
        ).fetchall()
        total = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]

    total_pages = (total + per_page - 1) // per_page
    return render_template('admin/users.html',
                           user=user, users=users, q=q,
                           page=page, total_pages=total_pages)

@app.route('/admin/posts')
@login_required
@admin_required
def admin_posts():
    db = get_db()
    user = current_user()
    page = request.args.get('page', 1, type=int)
    per_page = 20
    offset = (page - 1) * per_page

    posts = db.execute("""
        SELECT p.*, u.username, c.name as cat_name
        FROM posts p JOIN users u ON p.author_id = u.id
        JOIN categories c ON p.category_id = c.id
        ORDER BY p.created_at DESC LIMIT ? OFFSET ?
    """, (per_page, offset)).fetchall()
    total = db.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
    total_pages = (total + per_page - 1) // per_page
    return render_template('admin/posts.html',
                           user=user, posts=posts,
                           page=page, total_pages=total_pages, total=total)

@app.route('/admin/action', methods=['POST'])
@login_required
@admin_required
def admin_action():
    db = get_db()
    action = request.form.get('action')
    target_type = request.form.get('type')
    target_id = request.form.get('id', type=int)

    if action == 'ban_user':
        db.execute("UPDATE users SET is_banned = 1 WHERE id = ?", (target_id,))
        flash('用户已封禁', 'success')
    elif action == 'unban_user':
        db.execute("UPDATE users SET is_banned = 0 WHERE id = ?", (target_id,))
        flash('用户已解封', 'success')
    elif action == 'pin_post':
        db.execute("UPDATE posts SET is_pinned = 1 WHERE id = ?", (target_id,))
        flash('帖子已置顶', 'success')
    elif action == 'unpin_post':
        db.execute("UPDATE posts SET is_pinned = 0 WHERE id = ?", (target_id,))
        flash('帖子已取消置顶', 'success')
    elif action == 'lock_post':
        db.execute("UPDATE posts SET is_locked = 1 WHERE id = ?", (target_id,))
        flash('帖子已锁定', 'success')
    elif action == 'unlock_post':
        db.execute("UPDATE posts SET is_locked = 0 WHERE id = ?", (target_id,))
        flash('帖子已解锁', 'success')
    elif action == 'hide_post':
        db.execute("UPDATE posts SET is_hidden = 1 WHERE id = ?", (target_id,))
        flash('帖子已隐藏', 'success')
    elif action == 'show_post':
        db.execute("UPDATE posts SET is_hidden = 0 WHERE id = ?", (target_id,))
        flash('帖子已恢复显示', 'success')
    elif action == 'delete_comment':
        db.execute("UPDATE comments SET is_hidden = 1 WHERE id = ?", (target_id,))
        flash('评论已删除', 'success')
    elif action == 'promote_admin':
        db.execute("UPDATE users SET role = 'admin' WHERE id = ?", (target_id,))
        flash('用户已提升为管理员', 'success')

    db.commit()
    return redirect(request.referrer or url_for('admin_index'))

# ─── 文件下载 ─────────────────────────────────────────────────

@app.route('/download/<filename>')
def download_file(filename):
    from flask import send_from_directory
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename, as_attachment=True)

# ─── 错误页面 ─────────────────────────────────────────────────

@app.errorhandler(404)
def page_not_found(e):
    user = current_user()
    return render_template('error.html', user=user, code=404,
                           message='页面不存在'), 404

@app.errorhandler(403)
def forbidden(e):
    user = current_user()
    return render_template('error.html', user=user, code=403,
                           message='没有权限访问此页面'), 403

# ─── 启动 ─────────────────────────────────────────────────────

if __name__ == '__main__':
    import sys
    if sys.platform == 'win32':
        import io
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    init_db()
    print("=" * 50)
    print("Fire Emblem Forum Started!")
    print("=" * 50)
    print("URL: http://127.0.0.1:5000")
    print("Admin: admin / admin123")
    print("=" * 50)
    app.run(debug=True, host='127.0.0.1', port=5000, use_reloader=False)
