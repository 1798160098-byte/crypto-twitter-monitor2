#!/usr/bin/env python3
"""Crypto Twitter Monitor - 监控 KOL 推文 → n8n Webhook"""

from curl_cffi import requests
import time
import schedule
import random
import json
import os
from datetime import datetime
from flask import Flask, request, jsonify, send_from_directory
from threading import Thread, Lock

# ================= 配置加载 =================
CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'config.json')
config_lock = Lock()
last_check_time = None
last_check_results = []  # 最近一次检查结果
check_log = []  # 最近 50 条日志
MAX_LOG = 50

def load_config():
    """加载配置，文件不存在则返回默认"""
    try:
        with open(CONFIG_PATH) as f:
            return json.load(f)
    except:
        return {
            "accounts": [],
            "interval_minutes": 12,
            "n8n_webhook_url": "",
            "cookies": {},
            "bearer_token": "",
            "graphql_ids": {"UserByScreenName": "", "UserTweets": ""}
        }

def save_config(cfg):
    with config_lock:
        with open(CONFIG_PATH, 'w') as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)

# ================= Flask App =================
app = Flask(__name__)

@app.route('/')
def dashboard():
    return send_from_directory('static', 'dashboard.html')

@app.route('/api/config', methods=['GET'])
def api_get_config():
    cfg = load_config()
    # 脱敏：不返回完整 cookie
    safe = {k: v for k, v in cfg.items() if k != 'cookies'}
    safe['cookies_count'] = len(cfg.get('cookies', {}))
    safe['has_auth_token'] = bool(cfg.get('cookies', {}).get('auth_token'))
    return jsonify(safe)

@app.route('/api/config', methods=['POST'])
def api_update_config():
    """更新配置，只更新提供的字段"""
    data = request.get_json()
    if not data:
        return jsonify({"ok": False, "error": "no data"}), 400
    
    cfg = load_config()
    
    # 允许更新的字段
    if 'accounts' in data and isinstance(data['accounts'], list):
        cfg['accounts'] = [a.strip().lstrip('@') for a in data['accounts'] if a.strip()]
    if 'interval_minutes' in data and isinstance(data['interval_minutes'], (int, float)):
        minutes = int(data['interval_minutes'])
        if minutes < 1:
            return jsonify({"ok": False, "error": "间隔不能小于1分钟"}), 400
        cfg['interval_minutes'] = minutes
    if 'n8n_webhook_url' in data:
        cfg['n8n_webhook_url'] = data['n8n_webhook_url'].strip()
    if 'cookies' in data and isinstance(data['cookies'], dict):
        # 全量替换 cookies
        cfg['cookies'] = {k.strip(): v.strip() for k, v in data['cookies'].items() if v.strip()}
    if 'bearer_token' in data:
        cfg['bearer_token'] = data['bearer_token'].strip()
    if 'graphql_ids' in data and isinstance(data['graphql_ids'], dict):
        cfg['graphql_ids'].update(data['graphql_ids'])
    
    save_config(cfg)
    add_log(f"⚙️ 配置已更新: {list(data.keys())}")
    return jsonify({"ok": True, "updated": list(data.keys())})

@app.route('/api/config/raw', methods=['GET'])
def api_get_raw_config():
    """完整配置（含 cookie），用于网页编辑"""
    return jsonify(load_config())

@app.route('/api/config/cookie-simple', methods=['POST'])
def api_update_cookie_simple():
    """从浏览器复制的 cookie 字符串一键更新"""
    data = request.get_json()
    cookie_str = data.get('cookie_string', '')
    if not cookie_str:
        return jsonify({"ok": False, "error": "empty cookie string"}), 400
    
    new_cookies = {}
    for item in cookie_str.replace('\n', '').replace('\r', '').split(';'):
        if '=' in item:
            name, value = item.split('=', 1)
            new_cookies[name.strip()] = value.strip()
    
    if not new_cookies.get('auth_token'):
        return jsonify({"ok": False, "error": "auth_token 未找到，cookie 可能不完整"}), 400
    
    cfg = load_config()
    cfg['cookies'] = new_cookies
    save_config(cfg)
    add_log("🍪 Cookie 已更新（一键粘贴）")
    return jsonify({"ok": True, "cookies_count": len(new_cookies)})

@app.route('/api/run', methods=['POST'])
def api_trigger_run():
    """手动触发一次检查"""
    thread = Thread(target=run_once, daemon=True)
    thread.start()
    return jsonify({"ok": True, "message": "检查已触发，请查看 /api/log"})

@app.route('/api/status')
def api_status():
    cfg = load_config()
    return jsonify({
        "running": True,
        "last_check": last_check_time,
        "account_count": len(cfg.get('accounts', [])),
        "interval_minutes": cfg.get('interval_minutes', 12),
        "n8n_url": cfg.get('n8n_webhook_url', ''),
        "has_cookie": bool(cfg.get('cookies', {}).get('auth_token')),
        "last_results": last_check_results[-20:] if last_check_results else []
    })

@app.route('/api/log')
def api_log():
    return jsonify(check_log)

@app.route('/api/log/clear', methods=['POST'])
def api_clear_log():
    global check_log
    check_log = []
    return jsonify({"ok": True})

@app.route('/api/proxy-test', methods=['POST'])
def api_proxy_test():
    """测试 Cookie 有效性 — 服务端代理请求 X API"""
    from curl_cffi import requests as creq
    data = request.get_json()
    if not data or not data.get('token'):
        return jsonify({"ok": False, "error": "no token"}), 400
    cfg = load_config()
    cookies = cfg.get('cookies', {})
    gql_id = cfg.get('graphql_ids', {}).get('UserByScreenName', 'IGgvgiOx4QZndDHuD3x9TQ')
    bearer = cfg.get('bearer_token', '')
    variables = {"screen_name": "guoguoguo428", "withSafetyModeUserFields": False}
    features = {"hidden_profile_likes_enabled": False, "hidden_profile_subscriptions_enabled": False, "responsive_web_graphql_exclude_directive_enabled": True, "verified_phone_label_enabled": False, "subscriptions_verification_info_verified_since_enabled": True, "highlights_tweets_tab_ui_enabled": True, "creator_subscriptions_tweet_preview_api_enabled": True, "responsive_web_graphql_skip_user_profile_image_extensions_enabled": False, "responsive_web_graphql_timeline_navigation_enabled": True}
    try:
        r = creq.get(
            f'https://x.com/i/api/graphql/{gql_id}/UserByScreenName',
            params={'variables': json.dumps(variables), 'features': json.dumps(features), 'fieldToggles': json.dumps({"withAuxiliaryUserLabels": False})},
            cookies=cookies,
            headers={'authorization': f'Bearer {bearer}', 'x-csrf-token': cookies.get('ct0',''), 'x-twitter-auth-type': 'OAuth2Session', 'content-type': 'application/json'},
            impersonate="chrome110", timeout=15
        )
        if r.status_code == 200:
            user = r.json().get('data',{}).get('user',{}).get('result',{})
            if user:
                return jsonify({"ok": True, "screen_name": user.get('legacy',{}).get('screen_name',''), "rest_id": user.get('rest_id','')})
        return jsonify({"ok": False, "error": f"X returned {r.status_code}"})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)[:100]})

@app.route('/api/proxy-n8n-test', methods=['POST'])
def api_proxy_n8n_test():
    """测试 n8n webhook 连接"""
    data = request.get_json()
    url = data.get('url', '') if data else ''
    if not url:
        return jsonify({"ok": False, "error": "no url"}), 400
    try:
        r = requests.post(url, json={"test": True, "source": "crypto-monitor-ping"}, timeout=10)
        if r.status_code < 500:
            return jsonify({"ok": True, "status": r.status_code, "body": r.text[:100]})
        return jsonify({"ok": False, "error": f"n8n returned {r.status_code}"})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)[:100]})

# ================= 静态文件 =================
@app.route('/static/<path:path>')
def static_files(path):
    return send_from_directory('static', path)

def add_log(msg):
    global check_log
    ts = datetime.now().strftime('%H:%M:%S')
    check_log.append(f"[{ts}] {msg}")
    if len(check_log) > MAX_LOG:
        check_log = check_log[-MAX_LOG:]
    print(f"[{ts}] {msg}", flush=True)

def run_web():
    port = int(os.environ.get("PORT", 8090))
    app.run(host='0.0.0.0', port=port, debug=False)

# ================= 监控核心（逻辑不动）=================
user_id_cache = {}
last_seen_ids = {}

def get_user_id(username, cookies, headers, graphql_ids):
    if username in user_id_cache:
        return user_id_cache[username]
    
    url = f'https://x.com/i/api/graphql/{graphql_ids["UserByScreenName"]}/UserByScreenName'
    variables = {"screen_name": username, "withSafetyModeUserFields": False}
    features = {"hidden_profile_likes_enabled": False, "hidden_profile_subscriptions_enabled": False, "responsive_web_graphql_exclude_directive_enabled": True, "verified_phone_label_enabled": False, "subscriptions_verification_info_verified_since_enabled": True, "highlights_tweets_tab_ui_enabled": True, "creator_subscriptions_tweet_preview_api_enabled": True, "responsive_web_graphql_skip_user_profile_image_extensions_enabled": False, "responsive_web_graphql_timeline_navigation_enabled": True}
    fieldToggles = {"withAuxiliaryUserLabels": False}
    
    try:
        params = {'variables': json.dumps(variables), 'features': json.dumps(features), 'fieldToggles': json.dumps(fieldToggles)}
        r = requests.get(url, params=params, cookies=cookies, headers=headers, impersonate="chrome110", timeout=10)
        if r.status_code == 200:
            uid = r.json().get('data', {}).get('user', {}).get('result', {}).get('rest_id')
            if uid:
                user_id_cache[username] = uid
                return uid
    except:
        pass
    return None

def fetch_tweets(username, uid, cookies, headers, graphql_ids):
    url = f'https://x.com/i/api/graphql/{graphql_ids["UserTweets"]}/UserTweets'
    variables = {"userId": uid, "count": 20, "includePromotedContent": True, "withQuickPromoteEligibilityTweetFields": True, "withVoice": True, "withV2Timeline": True}
    features = {"rweb_tipjar_consumption_enabled": True, "responsive_web_graphql_exclude_directive_enabled": True, "verified_phone_label_enabled": False, "creator_subscriptions_tweet_preview_api_enabled": True, "responsive_web_graphql_timeline_navigation_enabled": True, "responsive_web_graphql_skip_user_profile_image_extensions_enabled": False, "communities_web_enable_tweet_community_results_fetch": True, "c9s_tweet_anatomy_moderator_badge_enabled": True, "articles_preview_enabled": True, "tweetypie_unmention_optimization_enabled": True, "responsive_web_edit_tweet_api_enabled": True, "graphql_is_translatable_rweb_tweet_is_translatable_enabled": True, "view_counts_everywhere_api_enabled": True, "longform_notetweets_consumption_enabled": True, "responsive_web_twitter_article_tweet_consumption_enabled": True, "tweet_awards_web_tipping_enabled": False, "creator_subscriptions_quote_tweet_preview_enabled": False, "freedom_of_speech_not_reach_fetch_enabled": True, "standardized_nudges_misinfo": True, "tweet_with_visibility_results_prefer_gql_limited_actions_policy_enabled": True, "tweet_with_visibility_results_prefer_gql_media_interstitial_enabled": True, "rweb_video_timestamps_enabled": True, "longform_notetweets_rich_text_read_enabled": True, "longform_notetweets_inline_media_enabled": True, "responsive_web_enhance_cards_enabled": False}
    fieldToggles = {"withArticlePlainText": False}

    try:
        params = {'variables': json.dumps(variables), 'features': json.dumps(features), 'fieldToggles': json.dumps(fieldToggles)}
        return requests.get(url, params=params, cookies=cookies, headers=headers, impersonate="chrome110", timeout=15)
    except:
        return None

def run_once():
    """单次检查（原有逻辑不变）"""
    global last_check_time, last_check_results
    last_check_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    last_check_results = []
    
    cfg = load_config()
    accounts = cfg.get('accounts', [])
    n8n_url = cfg.get('n8n_webhook_url', '')
    cookies_raw = cfg.get('cookies', {})
    bearer = cfg.get('bearer_token', '')
    graphql_ids = cfg.get('graphql_ids', {})
    
    if not accounts:
        add_log("⚠️ 无监控账号")
        return
    if not cookies_raw.get('auth_token'):
        add_log("❌ Cookie 中无 auth_token")
        return
    if not n8n_url:
        add_log("⚠️ n8n webhook URL 未配置")
        return
    
    csrf = cookies_raw.get('ct0', '')
    
    headers = {
        'authorization': f'Bearer {bearer}',
        'content-type': 'application/json',
        'x-csrf-token': csrf,
        'x-twitter-auth-type': 'OAuth2Session',
        'x-twitter-client-language': 'en',
        'referer': 'https://x.com/',
        'origin': 'https://x.com',
        'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36'
    }
    
    add_log(f"=== 开始检查 {len(accounts)} 个账号 ===")
    
    total_new = 0
    for username in accounts:
        uid = get_user_id(username, cookies_raw, headers, graphql_ids)
        if not uid:
            add_log(f"  @{username} → ❌ 无法获取ID")
            time.sleep(2)
            continue
            
        resp = fetch_tweets(username, uid, cookies_raw, headers, graphql_ids)
        
        if resp and resp.status_code == 200:
            try:
                user_data = resp.json().get('data', {}).get('user', {}).get('result', {})
                # X API changed: timeline moved from timeline_v2.timeline to timeline.timeline
                tl_container = user_data.get('timeline', {}) or user_data.get('timeline_v2', {})
                timeline = tl_container.get('timeline', {})
                instructions = timeline.get('instructions', [])
                
                entries = []
                for i in instructions:
                    if i.get('type') == 'TimelineAddEntries':
                        entries = i.get('entries', [])
                        break
                
                new_tweets = []
                for entry in entries:
                    if 'tweet' in entry['entryId']:
                        tweet_result = entry.get('content', {}).get('itemContent', {}).get('tweet_results', {}).get('result', {})
                        # Handle TweetWithVisibilityResults (tweet nested under 'tweet' key)
                        if not tweet_result.get('legacy',{}).get('id_str') and 'tweet' in tweet_result:
                            tweet_result = tweet_result['tweet']
                        
                        legacy = tweet_result.get('legacy')
                        
                        if legacy:
                            tid = legacy['id_str']
                            
                            if username not in last_seen_ids:
                                last_seen_ids[username] = tid
                                add_log(f"  @{username} → ✅ 初始化")
                                break
                            
                            if tid > last_seen_ids[username]:
                                full_text = ""
                                if 'note_tweet' in tweet_result:
                                    try:
                                        full_text = tweet_result['note_tweet']['note_tweet_results']['result']['text']
                                    except:
                                        full_text = legacy['full_text']
                                else:
                                    full_text = legacy['full_text']

                                tweet_data = {
                                    "id_str": tid,
                                    "full_text": full_text,
                                    "created_at": legacy['created_at']
                                }
                                new_tweets.append(tweet_data)

                if new_tweets:
                    new_tweets.sort(key=lambda x: x['id_str'])
                    total_new += len(new_tweets)
                    for t in new_tweets:
                        tid = t['id_str']
                        payload = {
                            "source": "monitor_v7_jackyi",
                            "author": username,
                            "content_raw": t['full_text'], 
                            "link": f"https://x.com/{username}/status/{tid}",
                            "timestamp": t['created_at']
                        }
                        try:
                            requests.post(n8n_url, json=payload, timeout=5)
                        except:
                            pass
                        last_seen_ids[username] = tid
                    add_log(f"  @{username} → 🚀 {len(new_tweets)} 条新推文")
                    last_check_results.append({
                        "username": username,
                        "new_count": len(new_tweets),
                        "latest": new_tweets[0]['full_text'][:80] if new_tweets else ""
                    })
                else:
                    if username in last_seen_ids:
                        add_log(f"  @{username} → 无更新")

            except Exception as e:
                add_log(f"  @{username} → 解析异常: {e}")

        elif resp and resp.status_code == 429:
            add_log(f"  @{username} → ⚠️ 限流，休息60秒")
            time.sleep(60)
        else:
            msg = resp.text[:50] if resp else "Error"
            add_log(f"  @{username} → ❌ {msg}")

        time.sleep(random.uniform(8, 15))
    
    add_log(f"=== 检查完成，共 {total_new} 条新推文 ===")
    # ================= 配置有间隔改动就更新 schedule =================
    new_interval = cfg.get('interval_minutes', 12)
    schedule.clear()
    schedule.every(new_interval).minutes.do(run_once)
    add_log(f"⏱ 下次检查: {new_interval} 分钟后")


# ================= 入口 =================
if __name__ == "__main__":
    cfg = load_config()
    interval = cfg.get('interval_minutes', 12)
    
    print("🌐 [System] 正在启动 Web 管理面板 + 监控...", flush=True)
    web_thread = Thread(target=run_web, daemon=True)
    web_thread.start()
    
    print(f"🔥 [System] 监控启动，{len(cfg.get('accounts',[]))} 个账号，每 {interval} 分钟", flush=True)
    add_log(f"🚀 系统启动 — {len(cfg.get('accounts',[]))} 个账号，间隔 {interval} 分钟")
    
    # 10 秒后跑第一次
    time.sleep(10)
    run_once()
    
    schedule.every(interval).minutes.do(run_once)
    while True:
        schedule.run_pending()
        time.sleep(1)
