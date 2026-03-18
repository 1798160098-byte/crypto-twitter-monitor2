from curl_cffi import requests
import time
import schedule
import random
import json
from datetime import datetime

# ================= 新增：Render Web 伪装需要的库 =================
from flask import Flask
from threading import Thread
import os

app = Flask(__name__)

@app.route('/')
def home():
    return "Twitter Monitor Bot is running and waiting for UptimeRobot!"

def run_web():
    # 动态获取 Render 分配的端口，默认 8080
    port = int(os.environ.get("PORT", 8080))
    # 必须监听 0.0.0.0 才能让外部访问
    app.run(host='0.0.0.0', port=port)
# ==========================================================


# ================= 配置区域 =================

# 已添加 Jackyi_ld
TARGET_ACCOUNTS = [
    "lubi366", "connectfarm1", "wolfyxbt", "Crypto_He", "BroLeon", 
    "0xcryptowizard", "one_snowball", "yueya_eth", "qlonline", 
    "ai_9684xtpa", "cz_binance", "heyibinance", "linwanwan823", "Jackyi_ld"
]

N8N_WEBHOOK_URL = "http://43.139.245.223:5678/webhook/6d6ea3d6-ba16-4d9d-9145-22425474ab48"

# ================= 🔴 核心凭证 =================

# 请确保这里填入的是最新的 Cookie
raw_cookie_str = """
guest_id=v1%3A176710344905549891; auth_token=c3778b43e1705ad15fd2e8b683087db33fb3aa1e; ct0=368af3c63dffcc690f8557421437270654944077c8fdd21103da457e4225508284c606385efa8dd6b74c5463e87eb42c0c91b68620b1e1827e0c8e8eb1db381efcc70fdce615e3d0351dc886b27b0cf0; lang=en; twid=u%3D2006001874949009408; personalization_id="v1_H+HZUYrPDKtvqjYJt3R+rw=="
"""

cookies = {}
for item in raw_cookie_str.split(';'):
    if '=' in item:
        name, value = item.split('=', 1)
        cookies[name.strip()] = value.strip()

csrf_token = cookies.get('ct0')

headers = {
    'authorization': 'Bearer AAAAAAAAAAAAAAAAAAAAANRILgAAAAAAnNwIzUejRCOuH5E6I8xnZz4puTs%3D1Zv7ttfk8LF81IUq16cHjhLTvJu4FA33AGWWjCpTnA',
    'content-type': 'application/json',
    'x-csrf-token': csrf_token,
    'x-twitter-auth-type': 'OAuth2Session',
    'x-twitter-client-language': 'en',
    'referer': 'https://x.com/',
    'origin': 'https://x.com',
    'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36'
}

# ================= ⚡️ 接口 ID =================

URL_ID = 'https://x.com/i/api/graphql/xc8f1g7BYqr6VTzTbvNlGw/UserByScreenName'
URL_TWEETS = 'https://x.com/i/api/graphql/9zyyd1hebl7oNWIPdA8HRw/UserTweets'

user_id_cache = {} 
last_seen_ids = {}

def get_user_id(username):
    if username in user_id_cache:
        return user_id_cache[username]
    
    variables = {"screen_name": username, "withSafetyModeUserFields": False}
    features = {"hidden_profile_likes_enabled": False, "hidden_profile_subscriptions_enabled": False, "responsive_web_graphql_exclude_directive_enabled": True, "verified_phone_label_enabled": False, "subscriptions_verification_info_verified_since_enabled": True, "highlights_tweets_tab_ui_enabled": True, "creator_subscriptions_tweet_preview_api_enabled": True, "responsive_web_graphql_skip_user_profile_image_extensions_enabled": False, "responsive_web_graphql_timeline_navigation_enabled": True}
    fieldToggles = {"withAuxiliaryUserLabels": False}
    
    try:
        params = {'variables': json.dumps(variables), 'features': json.dumps(features), 'fieldToggles': json.dumps(fieldToggles)}
        r = requests.get(URL_ID, params=params, cookies=cookies, headers=headers, impersonate="chrome110", timeout=10)
        if r.status_code == 200:
            uid = r.json().get('data', {}).get('user', {}).get('result', {}).get('rest_id')
            if uid:
                user_id_cache[username] = uid
                return uid
    except:
        pass
    return None

def fetch_tweets(username, uid):
    variables = {"userId": uid, "count": 20, "includePromotedContent": True, "withQuickPromoteEligibilityTweetFields": True, "withVoice": True, "withV2Timeline": True}
    features = {"rweb_tipjar_consumption_enabled": True, "responsive_web_graphql_exclude_directive_enabled": True, "verified_phone_label_enabled": False, "creator_subscriptions_tweet_preview_api_enabled": True, "responsive_web_graphql_timeline_navigation_enabled": True, "responsive_web_graphql_skip_user_profile_image_extensions_enabled": False, "communities_web_enable_tweet_community_results_fetch": True, "c9s_tweet_anatomy_moderator_badge_enabled": True, "articles_preview_enabled": True, "tweetypie_unmention_optimization_enabled": True, "responsive_web_edit_tweet_api_enabled": True, "graphql_is_translatable_rweb_tweet_is_translatable_enabled": True, "view_counts_everywhere_api_enabled": True, "longform_notetweets_consumption_enabled": True, "responsive_web_twitter_article_tweet_consumption_enabled": True, "tweet_awards_web_tipping_enabled": False, "creator_subscriptions_quote_tweet_preview_enabled": False, "freedom_of_speech_not_reach_fetch_enabled": True, "standardized_nudges_misinfo": True, "tweet_with_visibility_results_prefer_gql_limited_actions_policy_enabled": True, "tweet_with_visibility_results_prefer_gql_media_interstitial_enabled": True, "rweb_video_timestamps_enabled": True, "longform_notetweets_rich_text_read_enabled": True, "longform_notetweets_inline_media_enabled": True, "responsive_web_enhance_cards_enabled": False}
    fieldToggles = {"withArticlePlainText": False}

    try:
        params = {'variables': json.dumps(variables), 'features': json.dumps(features), 'fieldToggles': json.dumps(fieldToggles)}
        return requests.get(URL_TWEETS, params=params, cookies=cookies, headers=headers, impersonate="chrome110", timeout=15)
    except:
        return None

def main_loop():
    print(f"\n[{datetime.now().strftime('%H:%M:%S')}] === 启动监控 (含Jackyi_ld) ===", flush=True)
    
    if not csrf_token:
        print("❌ 错误: Cookie 无效！", flush=True)
        return

    for username in TARGET_ACCOUNTS:
        print(f"Checking: @{username} ... ", end="", flush=True)
        
        uid = get_user_id(username)
        if not uid:
            print(" -> ❌ 无法获取ID", flush=True)
            time.sleep(2)
            continue
            
        resp = fetch_tweets(username, uid)
        
        if resp and resp.status_code == 200:
            try:
                timeline = resp.json().get('data', {}).get('user', {}).get('result', {}).get('timeline_v2', {}).get('timeline', {})
                instructions = timeline.get('instructions', [])
                
                entries = []
                for i in instructions:
                    if i.get('type') == 'TimelineAddEntries':
                        entries = i.get('entries', [])
                        break
                
                new_tweets = []
                for entry in entries:
                    if 'tweet' in entry['entryId']:
                        # === 长推文解析逻辑 ===
                        tweet_result = entry.get('content', {}).get('itemContent', {}).get('tweet_results', {}).get('result', {})
                        legacy = tweet_result.get('legacy')
                        
                        if legacy:
                            tid = legacy['id_str']
                            
                            # 初始化检查
                            if username not in last_seen_ids:
                                last_seen_ids[username] = tid
                                print(f"✅ 初始化: {tid}", flush=True)
                                break
                            
                            if tid > last_seen_ids[username]:
                                # 🟢 修复逻辑：优先查找 note_tweet (长推文)，没有则用 full_text
                                full_text = ""
                                if 'note_tweet' in tweet_result:
                                    try:
                                        full_text = tweet_result['note_tweet']['note_tweet_results']['result']['text']
                                        print("   (检测到长推文，已提取完整内容)", flush=True)
                                    except:
                                        full_text = legacy['full_text']
                                else:
                                    full_text = legacy['full_text']

                                # 构造数据对象
                                tweet_data = {
                                    "id_str": tid,
                                    "full_text": full_text,
                                    "created_at": legacy['created_at']
                                }
                                new_tweets.append(tweet_data)

                if new_tweets:
                    new_tweets.sort(key=lambda x: x['id_str'])
                    print(f"🚀 新推文: {len(new_tweets)}条", flush=True)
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
                            requests.post(N8N_WEBHOOK_URL, json=payload, timeout=5)
                        except:
                            pass
                        last_seen_ids[username] = tid
                elif username in last_seen_ids:
                    print("无更新", flush=True)

            except Exception as e:
                print(f"解析异常: {e}", flush=True)

        elif resp and resp.status_code == 429:
            print("⚠️ 限流 (休息60s)", flush=True)
            time.sleep(60)
        else:
            msg = resp.text[:50] if resp else "Error"
            print(f"❌ 获取失败: {msg}", flush=True)

        time.sleep(random.uniform(8, 15))

    print("=== 休息 12 分钟 ===", flush=True)

if __name__ == "__main__":
    # ================= 新增：在独立线程启动网页服务 =================
    print("🌐 [System] 正在启动 Web 伪装服务...", flush=True)
    web_thread = Thread(target=run_web)
    # 设为守护线程，主程序退出时它也会自动退出
    web_thread.daemon = True 
    web_thread.start()
    # ==========================================================

    print("🔥 [System] 监控启动 (含Jackyi_ld)...", flush=True)
    main_loop()
    schedule.every(12).minutes.do(main_loop)

    while True:
        schedule.run_pending()
        time.sleep(1)
