#!/usr/bin/env python3
"""Build the initial catalog snapshot from APKPure public listing/detail pages.

This is a one-off bootstrap: it turns the app entries captured from
https://m.apkpure.com/ , /app , /game and the category pages into the same JSON
schema produced by ``scraper/apkpure.py``. Once the scheduled crawler runs,
``public/data/*.json`` is regenerated from live pages and this file is no
longer needed.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scraper.categories import fallback_categories  # noqa: E402

BASE = "https://apkpure.com"
ICON = "https://image.winudf.com/v2/image1/{}/icon.webp?w=204&fakeurl=1&type=.webp"
STAMP = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

# name, package, url-slug, category, rating, version, developer, downloads, updated, icon-hash
ROWS = [
    ("WhatsApp", "com.whatsapp", "whatsapp-android", "communication", 7.9, "2.26.48.78", "WhatsApp LLC", "100M+", "2026-12-10", "Y29tLndoYXRzYXBwX2ljb25fMTc4MDA2NDM0MV8wNzg"),
    ("WhatsApp Business", "com.whatsapp.w4b", "whatsapp-business-app", "communication", 8.0, "", "WhatsApp LLC", "", "", "Y29tLndoYXRzYXBwLnc0Yl9pY29uXzE3ODE2MzAzOTlfMDM3"),
    ("Telegram", "org.telegram.messenger", "telegram", "communication", 8.4, "", "Telegram FZ-LLC", "", "", "b3JnLnRlbGVncmFtLm1lc3Nlbmdlcl9pY29uXzE3ODA5OTQ1NTlfMDM0"),
    ("Messenger", "com.facebook.orca", "facebook-messenger", "communication", 7.6, "", "Meta Platforms, Inc.", "", "", "Y29tLmZhY2Vib29rLm9yY2FfaWNvbl8xNzgwNDQ4NjYwXzAyOQ"),
    ("Google Chrome", "com.android.chrome", "google-chrome-fast-secure", "communication", 8.0, "", "Google LLC", "50M+", "", "Y29tLmFuZHJvaWQuY2hyb21lX2ljb25femgtVFdfMTc4MTU1NzQwM18wNDA"),
    ("2nr premium", "pl.rs.sip.softphone.newapp", "2nr-premium", "communication", 7.6, "", "MobileLabs Sp. z o.o.", "", "", "cGwucnMuc2lwLnNvZnRwaG9uZS5uZXdhcHBfaWNvbl8xNzgwNTEwNzIyXzA2MQ"),
    ("Covideo", "covideo.com", "covideo", "communication", 9.1, "", "Covideo", "", "", "Y292aWRlby5jb21faWNvbl8xNzgzNTA2NzU5XzA0OQ"),
    ("Jäger App", "com.jaegerbau.jaegerapp.android", "j%C3%A4ger-app", "communication", None, "", "Jäger Bau GmbH", "", "", "Y29tLmphZWdlcmJhdS5qYWVnZXJhcHAuYW5kcm9pZF9pY29uXzE3ODE4NDUzODFfMDQ2"),
    ("Fm Stylo 107.9", "com.fmstylo1079", "fm-stylo-107-9", "communication", None, "", "Grupo Shock SA", "", "", "Y29tLmZtc3R5bG8xMDc5X2ljb25fMTc5NzI3OTUxN18wODM"),
    ("Amax", "br.net.flux.amax_phone", "amax", "communication", None, "", "AMAX.APP", "", "", "YnIubmV0LmZsdXguYW1heF9waG9uZV9pY29uXzE3ODEzMDI3NjJfMDgw"),
    ("Huwaa Voice Party", "com.app.huwaa", "huwaa-voice-party", "communication", None, "", "Darlington Lane, LLC", "", "", "Y29tLmFwcC5odXdhYV9pY29uXzE3ODQ1ODUzMDFfMDY0"),
    ("Westwood Compass", "com.simpplr.cb.westwoodcompass", "westwood-compass", "communication", None, "", "Simpplr Inc", "", "", "Y29tLnNpbXBwbHIuY2Iud2VzdHdvb2Rjb21wYXNzX2ljb25fMTc4OTk3OTIzOF8wODg"),
    ("Ping Kids Messenger", "kids.ping.app", "ping-kids-messenger", "communication", None, "", "SafeCircles", "", "", "a2lkcy5waW5nLmFwcF9pY29uXzE3Nzg0Njk2ODhfMDk3"),
    ("KChat: Secure Talk & Community", "com.kchat.app", "kchat-secure-talk-community", "communication", None, "", "Uney GmbH", "", "", "Y29tLmthY2hhdC5hcHBfaWNvbl8xNzg4NDQwMzNfMDYx"),
    ("SE-Solicitors", "app.uk.co.incase.sesolicitors", "se-solicitors", "communication", None, "", "Lavatech Limited", "", "", "YXBwLnVrLmNvLmluY2FzZS5zZXNvbGljaXRvcnNfaWNvbl8xNzkxNjgzMjU2XzA5NQ"),
    ("Radio Mana Totoral", "com.radiomanatotoral", "radio-mana-totoral", "communication", None, "", "Grupo Shock SA", "", "", "Y29tLnJhZGlvbWFuYXRvdG9yYWxfaWNvbl8xNzgzODk3NzUxXzA2MA"),
    ("Japan Web Proxy Browser", "com.japanese.browservpn", "japan-web-proxy-browser", "communication", None, "", "Kolin inc", "", "", "Y29tLmphcGFuZXNlLmJyb3dzZXJ2cG5faWNvbl8xNzczMTUzOTU4XzA1MA"),

    ("TikTok", "com.zhiliaoapp.musically", "tiktok-app", "social", 8.2, "", "TikTok Pte. Ltd.", "70M+", "", "Y29tLnpoaWxpYW9hcHAubXVzaWNhbGx5X2ljb25fMTc4MDkyNDkzOF8wNjI"),
    ("Facebook", "com.facebook.katana", "facebook-app", "social", None, "", "Meta Platforms, Inc.", "", "", "Y29tLmZhY2Vib29rLmthdGFuYV9pY29uXzE3ODA5NDQ4MzBfMDAy"),
    ("Facebook Lite", "com.facebook.lite", "facebook-lite-app", "social", None, "", "Meta Platforms, Inc.", "", "", "Y29tLmZhY2Vib29rLmxpdGVfaWNvbl9pZF8xNzgxNTYwMjg0XzAxMg"),
    ("Muse from Meta", "com.facebook.aura", "muse-from-meta", "social", None, "", "Meta Platforms, Inc.", "", "", "Y29tLmZhY2Vib29rLmF1cmFfaWNvbl8xNzg5OTUzNDA4XzA1Ng"),
    ("X", "com.twitter.android", "x-formerly-twitter", "news_and_magazines", 6.4, "", "X Corp.", "30M+", "", "Y29tLnR3aXR0ZXIuYW5kcm9pZF9pY29uX2lkXzE3Nzg2MDA5ODJfMDUz"),

    ("CapCut: Video & Photo Editor", "com.lemon.lvoverseas", "capcut-app", "video_players", 8.2, "", "Bytedance Pte. Ltd.", "30M+", "", "Y29tLmxlbW9uLmx2b3ZlcnNlYXNfaWNvbl8xNzY4MzIwMDQyXzA2Ng"),
    ("YouTube", "com.google.android.youtube", "youtube-app", "video_players", 7.7, "", "Google LLC", "80M+", "", "Y29tLmdvb2dsZS5hbmRyb2lkLnlvdXR1YmVfaWNvbl8xNzgwNDE4NDgzXzA0OA"),
    ("MovieBox - Movies & Tv Series", "com.reelscoutmovie.discovery", "moviebox-movies-tv-series", "entertainment", 0.0, "", "", "", "", "Y29tLnJlZWxzY291dG1vdmllLmRpc2NvdmVyeV9pY29uXzE3OTU5MjA0NzJfMDQ4"),
    ("IQ TV", "com.iqquality.tv", "iq-tv", "entertainment", None, "", "", "1K+", "", ""),

    ("Spotify: Music and Podcasts", "com.spotify.music", "spotify-app", "music_and_audio", None, "9.2.8.2987", "Spotify AB", "", "2026-12-08", "Y29tLnNwb3RpZnkubXVzaWNfaWNvbl8xNzgxNTQ0OTA0XzAzMg"),
    ("Dailymotion Social Video App", "com.dailymotion.dailymotion", "dailymotion-app", "video_players", None, "3.48.16", "Dailymotion", "", "2026-12-08", "Y29tLmRhaWx5bW90aW9uLmRhaWx5bW90aW9uX2ljb25fMTc1ODIwOTM0MF8wOTI"),
    ("Gyropad", "com.sharperstudio.gyropad", "gyropad", "entertainment", None, "3.0.1", "", "", "2026-11-21", "Y29tLnNoYXJwZXJzdHVkaW8uZ3lyb3BhZF9pY29uXzE3OTE2MDMyOTJfMDMy"),
    ("Topgolf", "com.topgolf.mobile", "topgolf", "sports", None, "4.18.2", "Topgolf", "", "2026-12-14", "Y29tLnRvcGdvbGYubW9iaWxlX2ljb25fMTc4MTIzODY5N18wMTY"),
    ("YPT - Study Timer & Tracker", "com.pallo.passiontimerscoped", "ypt-yeolpumta", "productivity", None, "810.1.38", "", "", "2026-12-14", "Y29tLnBhbGxvLnBhc3Npb250aW1lcnNjb3BlZF9pY29uXzE3ODE2MDgwOTZfMDI5"),
    ("REALITY-Become an Anime Avatar", "net.wrightflyer.le.reality", "reality-become-an-anime-avatar-app", "entertainment", None, "26.50.0", "", "", "2026-12-14", "bmV0LndyaWdodGZseWVyLmxlLnJlYWxpdHlfaWNvbl8xNzgwOTA5MDk4XzA0MQ"),
    ("OpenCut", "com.lestream.cut", "jian-hua", "video_players", None, "3.4.4", "", "", "2026-11-27", "Y29tLmxlc3RyZWFtLmN1dF9pY29uXzE3ODE2NDIwODRfMDE4"),
    ("DIGILYZR eWay", "com.app.digilyzr", "digilyzr-eway", "business", None, "15.1.3", "", "", "2026-12-04", "Y29tLmFwcC5kaWdpbHl6cl9pY29uXzE3NzI1MzU5MjFfMDYz"),

    ("ChatGPT", "com.openai.chatgpt", "chatgpt", "productivity", 7.1, "", "OpenAI", "", "", "Y29tLm9wZW5haS5jaGF0Z3B0X2ljb25fMTc4MTQ2NDczN18wODA"),
    ("Google Gemini", "com.google.android.apps.bard", "google-gemini", "productivity", 8.5, "", "Google LLC", "", "", "Y29tLmdvb2dsZS5hbmRyb2lkLmFwcHMuYmFyZF9pY29uXzE3ODA2OTY4MjZfMDU4"),
    ("Grok", "ai.x.grok", "grok-ai", "productivity", 6.4, "", "xAI", "", "", "YWkueC5ncm9rX2ljb25fZW4tVVNfMTc4MDkyNzMzNF8wODA"),
    ("File Manager", "com.alphainventor.filemanager", "file-manager", "tools", 9.6, "", "AlphaInventor", "", "", "Y29tLmFscGhhaW52ZW50b3IuZmlsZW1hbmFnZXJfaWNvbl8xNzgxMDI3NjI4XzA1Nw"),
    ("Microsoft Word: Edit Documents", "com.microsoft.office.word", "microsoft-word-edit-documents", "productivity", 8.9, "", "Microsoft Corporation", "", "", "Y29tLm1pY3Jvc29mdC5vZmZpY2Uud29yZF9pY29uXzE3ODQ5MjUxNDFfMDk3"),
    ("Ridmik Keyboard", "ridmik.keyboard", "ridmik-keyboard", "tools", 9.3, "", "Ridmik Lab", "", "", "cmlkbWlrLmtleWJvYXJkX2ljb25fMTc4MjkyMDE2NV8wMTI"),
    ("CamScanner- scanner, PDF maker", "com.intsig.camscanner", "camscanner-scanner-pdf-maker", "productivity", 9.1, "", "INTSIG Information Co.,Ltd", "", "", "Y29tLmludHNpZy5jYW1zY2FubmVyX2ljb25fMTc2MTIyNjE3NF8wNzM"),
    ("WPS Office-PDF, Word, Sheet", "cn.wps.moffice_eng", "wps-office-pdf-word-excel-ppt", "productivity", 8.3, "", "WPS SOFTWARE PTE. LTD.", "", "", "Y24ud3BzLm1vZmZpY2VfZW5nX2ljb25fMTc4MjI5ODI3N18wNTg"),
    ("Chrome Beta", "com.chrome.beta", "chrome-beta", "communication", 8.7, "", "Google LLC", "", "", "Y29tLmNocm9tZS5iZXRhX2ljb25faWRfMTc4MTYyNTMyN18wODA"),
    ("Shizuku", "moe.shizuku.privileged.api", "shizuku-app", "tools", 9.7, "", "Xingchen & Rikka", "", "", "bW9lLnNoaXp1a3UucHJpdmlsZWdlZC5hcGlfaWNvbl8xNzg4ODM0NzY2XzAxNQ"),
    ("ZArchiver", "ru.zdevs.zarchiver", "zarchiver-2025", "tools", 9.0, "", "ZDevs", "", "", "cnUuemRldnMuemFyY2hpdmVyX2ljb25fMTYwMzk4MTcwNV8wMjQ"),
    ("Downloader by AFTVnews", "com.esaba.downloader", "downloader-by-aftvnews-app", "tools", 9.5, "", "AFTVnews.com", "", "", "Y29tLmVzYWJhLmRvd25sb2FkZXJfaWNvbl8xNzgxMzExOTAyXzAzNA"),
    ("Game Turbo Mode Pro & FPS Tool", "com.scoregame.gameboosterpro", "game-booster-pro-launcher-app", "tools", None, "", "", "200K+", "", ""),
    ("APO: Aplikasi Pesanan Online", "com.alfamart.apo", "apo-aplikasi-pesanan-online", "tools", None, "", "", "2K+", "", ""),
    ("MobilisCare", "dz.mobilis.mcare", "mobiliscare", "communication", None, "", "", "2K+", "", ""),
    ("531 Workout Log - KeyLifts", "com.ultimate531", "531-workout-log-keylifts", "health_and_fitness", None, "", "", "1K+", "", ""),

    ("SHEIN-Shopping Online", "com.zzkko", "shein-fashion-shopping-online-for-android", "shopping", 9.0, "", "SHEIN", "", "", "Y29tLnp6a2tvX2ljb25fMTc2NTg5NzIzM18wNjY"),
    ("Amazon Shopping", "com.amazon.mShop.android.shopping", "amazon-shopping", "shopping", 8.5, "", "Amazon Mobile LLC", "", "", "Y29tLmFtYXpvbi5tU2hvcC5hbmRyb2lkLnNob3BwaW5nX2ljb25fMTc4MDkzNDUxOF8wNzM"),
    ("JioMart Online Shopping App", "com.jpl.jiomart", "jiomart-online-shopping-app", "shopping", 10.0, "", "Reliance Retail Ltd.", "", "", "Y29tLmpwbC5qaW9tYXJ0X2ljb25fMTc4MTYzODgwMV8wNzM"),
    ("Daraz Online Shopping App", "com.daraz.android", "daraz-online-shopping-app", "shopping", 8.6, "", "Daraz Mobile", "", "", "Y29tLmRhcmF6LmFuZHJvaWRfaWNvbl8xNzg1MTUwOTU4XzA5NA"),
    ("Lazada 10.10 Sale", "com.lazada.android", "lazada-6-6-super-wow-bargains", "shopping", 9.2, "", "Lazada Mobile", "", "", "Y29tLmxhemFkYS5hbmRyb2lkX2ljb25fMTc1NzY3OTgwMF8wNTE"),
    ("Shopee 10.10 Brands Festival", "com.shopee.my", "shopee-8-8-fashion-beauty", "shopping", 8.7, "", "Shopee", "", "", "Y29tLnNob3BlZS5teV9pY29uXzE3ODExNjI5ODhfMDU5"),
    ("Shopee Indonesia", "com.shopee.id", "shopee-id", "shopping", 8.2, "", "Shopee", "", "", "Y29tLnNob3BlZS5pZF9pY29uXzE3ODE2NzE2MzRfMDU3"),
    ("10.10 Shopee Thương Hiệu", "com.shopee.vn", "shopee-vn", "shopping", 7.8, "", "Shopee", "", "", "Y29tLnNob3BlZS52bl9pY29uXzE3OTAzNzUzNjlfMDIx"),
    ("Checkers Sixty60", "za.co.shoprite.sixty60", "checkers-sixty60", "shopping", 2.7, "", "Shoprite Checkers", "", "", "emEuY28uc2hvcHJpdGUuc2l4dHk2MF9pY29uXzE3ODExMTA4NTNfMDU2"),
    ("DealSeek: Coupons & Discounts", "com.dealseekorg.dealseek", "dealseek", "shopping", None, "", "", "", "", "Y29tLmRlYWxzZWVrb3JnLmRlYWxzZWVrX2ljb25fMTc3ODg2Mzg5MF8wMTg"),

    ("eFootball 2027", "jp.konami.pesam", "efootball-2026-mobile-android-app", "game_sports", 8.6, "", "KONAMI", "", "", "anAua29uYW1pLnBlc2FtX2ljb25fMTc4NzIwNjkwM18wMTk"),
    ("EA SPORTS FC Soccer Mobile 27", "com.ea.gp.fifamobile", "ea-sports-fc-mobile-26", "game_sports", 7.9, "", "ELECTRONIC ARTS", "20M+", "", "Y29tLmVhLmdwLmZpZmFtb2JpbGVfaWNvbl9lcy1FU18xNzkwMjE2NzIzXzAyOA"),
    ("Dream League Soccer 2027", "com.firsttouchgames.dls7", "dream-league-soccer-game", "game_sports", 7.5, "", "First Touch Games Ltd.", "", "", "Y29tLmZpcnN0dG91Y2hnYW1lcy5kbHM3X2ljb25fMTc5NjI5MjMyNl8wMTc"),
    ("TFT: Teamfight Tactics", "com.riotgames.league.teamfighttactics", "tft-tactics", "game_strategy", None, "", "Riot Games", "", "", "Y29tLnJpb3RnYW1lcy5sZWFndWUudGVhbWZpZ2h0dGFjdGljc19pY29uXzE3OTYyMTY4NjNfMDEz"),
    ("Dungeon Slasher: Action RPG", "com.nspgames.dungeonslasher", "dungeon-slasher-action-rpg", "game_role_playing", None, "", "NSP Games", "", "", "Y29tLm5zcGdhbWVzLmR1bmdlb25zbGFzaGVyX2ljb25fMTc5NTA1NjA2MV8wOTE"),
    ("Silver Palace", "com.elementagames.silverpalace.google", "silver-palace", "game_role_playing", 6.0, "", "Elementa Games", "", "", "Y29tLmVsZW1lbnRhZ2FtZXMuc2lsdmVycGFsYWNlLmdvb2dsZV9pY29uXzE3ODc5NjUzMTlfMDY5"),
    ("Car Parking Multiplayer", "com.olzhas.carparking.multyplayer", "car-parking-multiplayer-game", "game_simulation", 8.5, "", "olzhass", "10M+", "", "Y29tLm9semhhcy5jYXJwYXJraW5nLm11bHR5cGxheWVyX2ljb25fMTc4MjUzODg4OF8wMDg"),
    ("Car Parking Multiplayer 2", "com.olzhas.carparking.multyplayer2", "car-parking-multiplayer-2", "game_simulation", 9.0, "", "olzhass", "", "", "Y29tLm9semhhcy5jYXJwYXJraW5nLm11bHR5cGxheWVyMl9pY29uXzE3ODgyNDU1NjJfMDMy"),
    ("Free Fire: Storm Arena", "com.dts.freefireth", "free-fire-app", "game_action", 8.6, "", "GARENA INTERNATIONAL I", "", "", "Y29tLmR0cy5mcmVlZmlyZXRoX2ljb25fMTc5NjE5MjgzMV8wMDk"),
    ("Free Fire MAX: Storm Arena", "com.dts.freefiremax", "free-fire-max-game", "game_action", 8.7, "", "GARENA INTERNATIONAL I", "30M+", "", "Y29tLmR0cy5mcmVlZmlyZW1heF9pY29uXzE3OTU2ODk5MTBfMDQz"),
    ("Tank Busters: Cannon Battle", "com.tank.busters", "tank-busters", "game_action", None, "", "", "1K+", "", "Y29tLnRhbmsuYnVzdGVyc19pY29uXzE3ODgyMjk5NjZfMDAw"),
    ("RTHD Offroad online game", "com.HeavyMental.RTHD", "rthd-offroad-online-game", "game_simulation", None, "", "", "100K+", "", "Y29tLkhlYXZ5TWVudGFsLlJUSERfaWNvbl8xNzgzMjA5Mjg0XzA5NQ"),
    ("Static Shift Racing", "com.timblojimbo.ssr", "static-shift-racing", "game_racing", None, "", "", "200K+", "", "Y29tLnRpbWJsb2ppbWJvLjNzcl9pY29uXzE3ODI2MDEwMTJfMDUz"),
    ("Tekken 3", "com.androidapks.tekken3", "tekken-3-game", "game_action", None, "", "", "", "", ""),
    ("Roblox VN", "com.roblox.client.vnggames", "roblox-vng-game", "game_adventure", None, "", "", "", "", ""),
    ("Fish Sort Puzzle", "triple.sorting.bubble.fish.match", "fish-sort-puzzle-match-game", "game_puzzle", None, "2.3111", "", "", "2026-12-12", "dHJpcGxlLnNvcnRpbmcuYnViYmxlLmZpc2gubWF0Y2hfaWNvbl8xNzk1MTc2ODQwXzA0NQ"),
    ("Pixel Flow!", "com.loomgames.pixelflow", "pixel-flow", "game_puzzle", None, "0.40.3", "", "", "2026-12-14", "Y29tLmxvb21nYW1lcy5waXhlbGZsb3dfaWNvbl8xNzYwNDEyOTE0XzA4OA"),
    ("Cube Land Puzzle Game", "com.rotatelab.cubeblast", "cube-land-puzzle-game", "game_puzzle", None, "0.6.8", "", "", "2026-12-14", "Y29tLnJvdGF0ZWxhYi5jdWJlYmxhc3RfaWNvbl8xNzc5NDg1NzY0XzA3NQ"),
    ("Words of Wonders: Crossword", "com.fugo.wow", "words-of-wonders-crossword", "game_word", None, "5.10.10", "", "", "2026-12-01", "Y29tLmZ1Z28ud293X2ljb25fMTc4MTE5NzQyM18wNzI"),
    ("Last Asylum: Plague", "com.phs.global", "last-asylum-plague", "game_strategy", None, "1.0.129", "", "", "2026-12-10", "Y29tLnBocy5nbG9iYWxfaWNvbl8xNzYxODA1NjU3XzAwOA"),
    ("Block Out! - Color Sort Puzzle", "com.grandgames.catblockjam", "block-out-color-sort-puzzle", "game_puzzle", None, "1533", "", "", "2026-12-11", "Y29tLmdyYW5kZ2FtZXMuY2F0YmxvY2tqYW1faWNvbl8xNzg4ODY0MzkwXzA4Nw"),
    ("Boing Boing Animals", "com.FivekraD.BoingBoingAnimals", "boing-boing-animals", "game_casual", None, "1.4.30", "", "", "2026-11-13", "Y29tLkZpdmVrcmFELkJvaW5nQm9pbmdBbmltYWxzX2ljb25fMTc4NjY5NTc5MV8wMTM"),
    ("Etiket Tofask - Doğan Şahin", "com.PtronPlayDigital.EtiketTofask", "etiket-tofask-do%C4%9Fan-%C5%9Fahin", "game_racing", None, "737", "", "", "2026-11-09", "Y29tLlB0cm9uUGxheURpZ2l0YWwuRXRpa2V0VG9mYXNrX2ljb25fMTc4MzQ3MzM0NV8wMTQ"),
    ("Embabi Games", "com.footballauction.app", "embabi-games", "game_sports", None, "1.3.97", "", "", "2026-12-14", "Y29tLmZvb3RiYWxsYXVjdGlvbi5hcHBfaWNvbl8xNzk2Nzk3MDE4XzAzMQ"),
    ("HyFun: Cloud Gaming", "com.hyfun.cloudgame.platform", "hyfun-cloud-gaming", "game_action", None, "1.3.28.261121", "", "", "2026-11-21", "Y29tLmh5ZnVuLmNsb3VkZ2FtZS5wbGF0Zm9ybV9pY29uXzE3OTM2NDI0ODJfMDI4"),
    ("Winline RU", "ru.winline.android", "winline-ru", "game_sports", None, "", "", "1K+", "", ""),
]


def slugify(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "app"


def build():
    apps = []
    for name, package, slug, category, rating, version, developer, downloads, updated, icon_hash in ROWS:
        detail_url = f"{BASE}/{slug}/{package}"
        download_page = f"{detail_url}/download"
        app = {
            "package": package,
            "name": name,
            "slug": slug,
            "category": {"slug": category, "name": next((c["name"] for c in fallback_categories() if c["slug"] == category), category.replace("_", " ").title())},
            "categories": [category],
            "group": "games" if category.startswith("game_") else "apps",
            "version": version,
            "size": "",
            "size_bytes": 0,
            "developer": developer,
            "rating": rating,
            "rating_count": None,
            "downloads": downloads,
            "download_count": 0,
            "updated_on": updated,
            "requires_android": "",
            "content_rating": "",
            "description": "",
            "whats_new": "",
            "icon": ICON.format(icon_hash) if icon_hash else "",
            "screenshots": [],
            "banner": "",
            "detail_url": detail_url,
            "download_page": download_page,
            "download_url": "",
            "download_type": "APK",
            "download": download_page,
            "source": "https://m.apkpure.com/",
            "first_seen": STAMP,
            "last_changed": STAMP,
        }
        if package == "com.whatsapp":
            base = "https://image.winudf.com/v2/image1/"
            app.update({
                "size": "173.0 MB",
                "size_bytes": 181403648,
                "requires_android": "Android 6.0+",
                "content_rating": "Everyone",
                "description": "WhatsApp is a messaging and calling app that supports private communication across devices, with end-to-end encryption, voice and video calls, channels and Meta AI.",
                "whats_new": "You can now choose to share recent group history with new members when you add them to a group. Group calls now include the ability to transfer calls between mobile and desktop, add a waiting room for call links, and pin a participant to a bigger tile.",
                "download_url": "https://d.apkpure.com/b/XAPK/com.whatsapp?version=latest",
                "download_type": "XAPK",
                "download": "https://d.apkpure.com/b/XAPK/com.whatsapp?version=latest",
                "screenshots": [
                    base + "Y29tLndoYXRzYXBwX3NjcmVlbl9maWxfMF8xNzg4NDAxMTE2XzAzNw/screen-0.webp?fakeurl=1&type=.webp",
                    base + "Y29tLndoYXRzYXBwX3NjcmVlbl9maWxfMV8xNzg4NDAxMTE3XzA2OQ/screen-1.webp?fakeurl=1&type=.webp",
                    base + "Y29tLndoYXRzYXBwX3NjcmVlbl9maWxfMl8xNzg4NDAxMTE3XzA2Mw/screen-2.webp?fakeurl=1&type=.webp",
                ],
            })
        apps.append(app)

    apps.sort(key=lambda a: a["name"].lower())
    categories = []
    for category in fallback_categories():
        items = [a for a in apps if category["slug"] in a["categories"]]
        category = dict(category)
        category["app_count"] = len(items)
        category["icon"] = items[0]["icon"] if items else ""
        category["api_url"] = f"/api/categories/{category['slug']}"
        categories.append(category)

    data_hash = hashlib.sha256(json.dumps(apps, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    meta = {
        "source": "https://m.apkpure.com/",
        "schema_version": 1,
        "generated_at": STAMP,
        "data_hash": data_hash,
        "app_count": len(apps),
        "category_count": len(categories),
        "new_updates": 0,
        "crawl": {
            "pages_per_category": 0,
            "max_apps": len(apps),
            "transports": ["seed"],
            "fetched": 0,
            "blocked": 0,
            "errors": 0,
            "duration_seconds": 0,
            "robots": "https://apkpure.com/robots.txt",
            "note": "Bootstrap snapshot captured from APKPure public listing pages; the scheduled crawler replaces it.",
        },
    }
    return apps, categories, [], meta


def main():
    apps, categories, updates, meta = build()
    out = Path("public/data")
    (out / "by-category").mkdir(parents=True, exist_ok=True)
    for filename, payload in (("apps.json", apps), ("categories.json", categories), ("updates.json", updates), ("meta.json", meta)):
        (out / filename).write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    for category in categories:
        items = [a for a in apps if category["slug"] in a["categories"]]
        (out / "by-category" / f"{category['slug']}.json").write_text(json.dumps({
            "category": category,
            "meta": {"total": len(items), "generated_at": STAMP},
            "data": items,
        }, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"seed snapshot: {len(apps)} apps / {len(categories)} categories -> {out}")


if __name__ == "__main__":
    main()
