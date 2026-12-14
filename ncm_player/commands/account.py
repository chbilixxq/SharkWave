#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import threading
import time
from typing import TYPE_CHECKING, List, Optional, Tuple

from ..ansi import center_ansi
from ..client import ApiError, NetworkError, friendly_code_message
from ..i18n import t
from ..providers.netease import NeteaseProvider
from ..qrcode.render import qr_terminal_lines
from ..security import credential_from_env, read_credential_line
from ..textwidth import out_width, slice_disp
from ..ui.prompt import prompt_secret
from .helpers import reject_extra_args
from .registry import command

if TYPE_CHECKING:  # 仅用于类型注解，避免循环导入
    from ..app import Application

def start_qr_login(app: Application, poll_id: Optional[int] = None) -> None:
    """扫码登录：二维码优先用全屏视图展示，并后台轮询状态。

    运行在独立线程里（不占任务队列），并以 poll_id 做代次互斥：
    再次 login qr 会生成新二维码并让旧轮询自然退出。
    """
    if poll_id is None:
        poll_id = app.qr_poll_id
    app.busy = t('获取二维码…')
    try:
        key = app.api.qr_key()
    except ApiError as exc:
        app.error(t('获取二维码失败：{_exc_message}', _exc_message=exc.message))
        return
    except Exception as exc:      # noqa: BLE001
        app.error(t('获取二维码失败：{exc}', exc=exc))
        return
    finally:
        # 取到 key（或失败退出）都要把“正在…”提示收掉 ——
        # 后面渲染二维码是本地活儿，不用占着提示（P2-9）
        app.busy = ""
    if app.qr_poll_id != poll_id:
        return                     # 已被更新的 login qr 取代
    url = NeteaseProvider.qr_url(key)
    lines = qr_terminal_lines(url, app)
    need = (len(lines) + 3) if lines else 0

    view_ok = False
    if lines and getattr(app, "supports_browse", False) and app.screen_rows >= need:
        # TUI 且行数足够：进入全屏二维码视图（输出缓冲区太矮，装不下二维码）
        app.browse = False
        app.qr_active = True
        app.qr_lines = lines
        app.qr_url = url
        app.qr_need_rows = need
        app.qr_status = t('等待扫码… 请用网易云音乐 App 扫描')
        view_ok = True
    elif lines and not getattr(app, "supports_browse", False) \
            and app.screen_rows >= need:
        # 纯文本模式（TTY）：逐行打印，依赖终端自然滚动
        app.heading(t('扫码登录'))
        app.println(t('请用网易云音乐 App 扫描下方二维码，或在浏览器打开链接确认'),
                    "text")
        for ln in lines:
            app.println(center_ansi(ln, out_width(app)))
        app.println(url, "info")
        app.println(t('等待扫码…（二维码 3 分钟内有效）'), "muted")
        view_ok = True

    if not view_ok:
        # 二维码放不下 / 无彩色 → 给出可直接打开的登录链接与明确原因
        app.heading(t('扫码登录'))
        app.println(url, "info")
        if not lines:
            if app.theme.enabled:
                reason = t('终端过窄（宽度不足以容纳二维码）')
            elif os.environ.get("NO_COLOR"):
                reason = (t('检测到 NO_COLOR=1 已禁用彩色输出，而二维码需要黑白底色才能识别'))
            else:
                reason = t('彩色输出已关闭（--mono 或主题 mono），二维码需要彩色')
        else:
            reason = t('终端行数不足（需约 {need} 行，当前 {_app_screen_rows} 行）', need=need, _app_screen_rows=app.screen_rows)
        app.info(t('二维码未显示：{reason}。请放大终端后重试 login qr，或用手机打开上面的链接完成确认', reason=reason))
        app.println(t('    说明：在电脑浏览器打开链接登录的是网页版（登录态留在浏览器）；想让程序内也登录，可执行 login cookie（按提示掩码粘贴 MUSIC_U）'), "muted")

    def poll() -> None:
        deadline = time.time() + 180
        last: Optional[int] = None
        net_warned = False

        def current() -> bool:
            # 只有“当代次”的轮询才允许改视图状态 / 输出消息，
            # 否则旧线程退出时会把新二维码视图误关掉
            return app.qr_poll_id == poll_id

        try:
            while (time.time() < deadline and app.running and current()):
                try:
                    res = app.api.qr_check(key)
                except NetworkError as exc:
                    # 网络抖动：不是「扫码登录失败」，更不是「扫码被拒」。
                    # 以前整个轮询被一次网络抖动打断，用户看到的是
                    # 「扫码登录中断」——他会以为二维码废了，重新扫一遍（P3-20）。
                    # 现在只是跳过这一轮，接着轮询（提示只报一次，别刷屏）。
                    if not net_warned:
                        net_warned = True
                        app.warn(t('网络错误，正在重试扫码登录…'))
                        app.println(exc.message, "muted")
                    time.sleep(2)
                    continue
                net_warned = False
                if not current():
                    return
                code = res.get("code")
                if code == 803:
                    app.api.save_cookies()
                    app.qr_active = False
                    app.ok(t('登录成功，欢迎回来！'))
                    app.run_job(t('读取账号'), app._load_profile_quiet)
                    return
                if code == 802 and last != 802:
                    app.qr_status = t('已扫码，请在手机上确认登录…')
                    app.info(t('已扫码，请在手机上确认登录…'))
                elif code == 800:
                    app.qr_active = False
                    app.qr_status = t('二维码已过期')
                    app.warn(t('二维码已过期，请重新输入 login qr'))
                    return
                elif code not in (801, 802, 803, None) and code != last:
                    app.qr_active = False
                    app.error(t('扫码登录失败：{_friendly_code_message_code__str_res_get__message___or_____}', _friendly_code_message_code__str_res_get__message___or_____=friendly_code_message(code, str(res.get('message') or ''))))
                    return
                elif code == 801:
                    app.qr_status = t('等待扫码… 请用网易云音乐 App 扫描')
                last = code
                time.sleep(2)
            if current():                # 超时（被新 login qr 取代时静默退出）
                app.qr_active = False
                app.warn(t('扫码登录超时，可重新输入 login qr'))
        except Exception as exc:      # noqa: BLE001
            if current():
                app.qr_active = False
                app.error(t('扫码登录中断：{exc}', exc=exc))

    # 轮询放独立线程，不占用后台任务队列：
    # worker 是单线程串行的，占用它会让 download / add 等任务全部排队
    # （轮询最长 3 分钟，足以让界面看起来「卡住了」）。
    threading.Thread(target=poll, daemon=True).start()


#: 兼容旧名：解析逻辑已经搬到 ncm_player/security.py（凭证解析归安全模块）
from ..security import parse_cookie_token  # noqa: F401


def import_browser_cookie(app: Application, token: str) -> None:
    """把浏览器里已登录的凭证导入程序。

    「凭证长什么样、放在哪个域」各家服务不一样，所以**由音源提供方负责**
    （见 :meth:`ncm_player.providers.base.MusicProvider.import_cookie`），
    命令层只负责拿到字符串再转过去。
    """
    try:
        profile = app.api.import_cookie(token)
    except NotImplementedError:
        app.error(t('当前音源不支持导入 Cookie 凭证'))
        return
    except NetworkError as exc:
        # 网络故障 ≠ 凭证无效：说清楚，免得用户以为 Cookie 过期了
        # 一遍遍重新登录（P3-20）。这一支必须排在 `except ApiError` 前面 ——
        # NetworkError 是 ApiError 的子类。
        app.error(t('网络错误，暂时无法验证 Cookie 是否有效'))
        app.println(exc.message, "muted")
        app.println(t('    提示：这是网络抖动，不是登录状态的问题 —— 网络恢复后重试 login cookie 即可，不必重新登录'), "muted")
        return
    except ApiError as exc:
        app.error(exc.message)
        return
    except Exception as exc:      # noqa: BLE001
        app.error(t('Cookie 未生效：{exc}', exc=exc))
        return
    app.user = profile
    app.ok(t('登录成功：{_profile_get__nickname__}（UID {_profile_get__userId__}）',
             _profile_get__nickname__=profile.get('nickname'),
             _profile_get__userId__=profile.get('userId')))


def do_sms_login(app: Application, phone: str, code: str,
                 country: str = "86") -> None:
    """用短信验证码完成登录（也供命令行直接带验证码调用）。"""
    if not code.isdigit():
        app.error(t('验证码应为数字'))
        return
    try:
        res = app.api.login_cellphone(phone, password="", captcha=code,
                                      countrycode=country)
    except NetworkError as exc:
        # 网络故障 ≠ 验证码错（P3-22）：
        # 前半截写「登录失败」会把人往「验证码打错了 / 号码不对」上引，
        # 真相（网络）只占后半截。改成「网络故障」开头，措辞与 P3-20
        # 的凭证校验一致，并明确说明不必重新登录。
        # NetworkError 是 ApiError 的子类，这一支**必须**排在下面那支前面。
        app.error(t('网络故障，暂时无法完成短信登录'))
        app.println(exc.message, "muted")
        app.println(t('    提示：这是网络抖动，不是验证码的问题 —— 网络恢复后重试即可，不必重新登录'), "muted")
        return
    except ApiError as exc:
        app.error(t('登录失败：{_exc_message}', _exc_message=exc.message))
        return
    except Exception as exc:      # noqa: BLE001
        app.error(t('登录失败：{exc}', exc=exc))
        return
    if res.get("code") == 200:
        app.api.save_cookies()
        app.ok(t('登录成功！'))
        app.run_job(t('读取账号'), app._load_profile_quiet)
        return
    msg = str(res.get("message") or res.get("msg") or "")
    app.error(t('登录失败：') + friendly_code_message(res.get("code"), msg))
    if res.get("code") in (406, 405, 412, -460, -462):
        app.println(t('    提示：可能需要图形验证码或触发了风控，可稍后再试，或改用 login qr / login cookie'), "muted")


# --------------------------------------------------------------------------
# cmd_login 的零件
#
# 命令本身只做一件事：判断子命令并分发。
# 每种登录方式各是一个独立的小函数，行为与拆分前**逐字一致**。
# --------------------------------------------------------------------------

#: 国际区号表（``+852…`` 这类号码用它拆出国家码）
#: 按长度从长到短匹配，先匹配到的即为国家码。
_LOGIN_COUNTRY_CODES = (
    "888", "886", "853", "852", "850", "880", "856", "855",
    "81", "82", "84", "65", "60", "62", "63", "64", "66", "67",
    "90", "91", "92", "93", "94", "95", "96", "97", "98", "99",
    "7", "20", "27", "30", "31", "32", "33", "34", "35", "36",
    "37", "38", "39", "40", "41", "42", "43", "44", "45", "46",
    "47", "48", "49", "50", "51", "52", "53", "54", "55", "56",
    "57", "58", "59", "211", "212", "213", "216", "218", "220",
    "221", "222", "223", "224", "225", "226", "227", "228", "229",
    "230", "231", "232", "233", "234", "235", "236", "237", "238",
    "239", "240", "241", "242", "243", "244", "245", "246", "247",
    "248", "249", "250", "251", "252", "253", "254", "255", "256",
    "257", "258", "260", "261", "262", "263", "264", "265", "266",
    "267", "268", "269", "290", "291", "297", "298", "299", "358",
    "370", "371", "372", "373", "374", "375", "376", "377", "378",
    "380", "381", "382", "383", "385", "386", "387", "389", "580",
    "590", "591", "592", "593", "594", "595", "596", "597", "598",
    "599", "672", "673", "674", "675", "676", "677", "678", "679",
    "680", "681", "682", "683", "685", "686", "687", "688", "689",
    "690", "691", "692", "851", "8531", "855", "856", "880", "881",
    "882", "883", "886", "888", "960", "961", "962", "963", "964",
    "965", "966", "967", "968", "970", "971", "972", "973", "974",
    "975", "976", "977", "979", "991", "992", "993", "994", "995",
    "996", "998", "977",
)


def _login_qr(app: Application) -> None:
    """扫码登录：开一个新轮询，取代上一次。"""
    app.qr_poll_id += 1              # 取代上一次轮询
    threading.Thread(target=start_qr_login, args=(app, app.qr_poll_id),
                     daemon=True).start()


def _split_country_code(app: Application,
                        phone: str) -> Optional[Tuple[str, str]]:
    """把 ``+85212345678`` 拆成 ``("852", "12345678")``。

    识别不出国家码时给出提示并返回 ``None``。
    """
    digits = phone[1:]
    matched = None
    for cc in sorted(_LOGIN_COUNTRY_CODES, key=len, reverse=True):
        if digits.startswith(cc) and len(digits) - len(cc) >= 5:
            matched = cc
            break
    if matched is None:
        app.error(t('无法识别国家码：请只填数字手机号（默认 +86），或使用 login qr / login cookie'))
        return None
    return matched, digits[len(matched):]


def _prompt_sms_code(app: Application, phone: str, country: str) -> None:
    """没直接给验证码：先发短信，再在程序内输入收到的验证码。"""
    def on_code(received: str) -> None:
        received = received.strip()
        if not received:
            app.warn(t('已取消输入验证码'))
            return
        if not received.isdigit():
            app.error(t('验证码应为数字，请重新 login sms <手机号>'))
            return
        app.run_job(t('短信登录'),
                    # 国家码必须带上（P3-24）：
                    # 以前这里只传了手机号和验证码，country 退回默认的 86，
                    # 于是 `login sms +852…` 走「程序内输入验证码」这条路时
                    # 国际号码被当成中国大陆号码提交，登不进去。
                    lambda: do_sms_login(app, phone, received, country))

    def do_send() -> None:
        try:
            res = app.api.send_captcha(phone, ctcode=country)
        except NetworkError as exc:
            # 网络故障 ≠ 手机号有问题（与 P3-22 同一件事）：
            # 前半截别写「发送验证码失败」，会把人往「号码填错了」上引。
            app.error(t('网络故障，暂时无法发送验证码'))
            app.println(exc.message, "muted")
            app.println(t('    提示：这是网络抖动 —— 网络恢复后重试即可'), "muted")
            return
        except ApiError as exc:
            app.error(t('发送验证码失败：{_exc_message}', _exc_message=exc.message))
            return
        except Exception as exc:      # noqa: BLE001
            app.error(t('发送验证码失败：{exc}', exc=exc))
            return
        if res.get("code") != 200:
            app.error(t('发送验证码失败：') + friendly_code_message(
                res.get("code"), str(res.get("message") or res.get("msg") or "")))
            return
        app.ok(t('验证码已发送，请查收短信'))
        prompt_secret(app, t('请输入短信验证码：'), on_code, secure=False)

    app.run_job(t('发送验证码'), do_send)


def _login_sms(app: Application, args: List[str]) -> None:
    """短信验证码登录。"""
    phone = args[1].strip() if len(args) > 1 else ""
    code = args[2].strip() if len(args) > 2 else ""
    if not phone:
        app.error(t('用法：login sms <手机号> [验证码]'))
        app.println(t('    不带验证码时会先发送短信，然后在程序内输入收到的验证码完成登录'), "muted")
        app.println(t('    国家码默认 86；如需其它国家码请用 +区号 手机号（如 +852…）'), "muted")
        return
    country = "86"
    if phone.startswith("+"):
        parts = _split_country_code(app, phone)
        if parts is None:
            return
        country, phone = parts
    if not phone.isdigit() or not (5 <= len(phone) <= 15):
        app.error(t('手机号格式不对：{phone}（请只填数字）', phone=phone))
        return
    if code:
        app.run_job(t('短信登录'),
                    lambda: do_sms_login(app, phone, code, country))
        return
    _prompt_sms_code(app, phone, country)


def _login_cookie(app: Application, args: List[str]) -> None:
    """导入浏览器里已登录的凭证。"""
    token = " ".join(args[1:]).strip()
    if token == "-":
        # 从标准输入读（密码管理器 / 管道喂进来，不进 shell 历史）
        token = read_credential_line()
        if not token:
            app.error(t('没有从标准输入读到凭证'))
            return
    if not token:
        # 优先用环境变量：NCM_MUSIC_U='...' sharkwave
        token = credential_from_env()
        if token:
            app.info(t('已从环境变量 NCM_MUSIC_U 读取凭证'))
        else:
            # 都没有 → 先说明怎么拿，再掩码输入（不回显、不进历史）
            app.println(t('    浏览器登录 music.163.com 后按 F12 →应用/存储 → Cookie → 复制 MUSIC_U 的值（可连 __csrf 一起整段粘贴）'), "muted")
            app.println(t('    粘贴后按回车确认；输入过程不会回显，也不会写入历史记录'), "muted")

            def on_token(value: str) -> None:
                value = value.strip()
                if not value:
                    app.warn(t('已取消输入凭证'))
                    return
                app.run_job(t('导入 Cookie'),
                            lambda: import_browser_cookie(app, value))
            prompt_secret(app, t('请粘贴 MUSIC_U：'), on_token, secure=True)
            return
    app.run_job(t('导入 Cookie'), lambda: import_browser_cookie(app, token))


def _login_password(app: Application, args: List[str],
                    email_mode: bool = False) -> None:
    """手机号 + 密码（``email_mode=False``）或邮箱 + 密码登录。"""
    if len(args) < 2:
        if email_mode:
            app.error(t('用法：login email <邮箱>'))
        else:
            app.error(t('用法：login pass <手机号>　（密码将在下一步安全输入）'))
        return
    account = args[1]

    def done(pwd: str) -> None:
        if not pwd:
            app.warn(t('已取消登录'))
            return

        def work() -> None:
            if email_mode:
                res = app.api.login_email(account, pwd)
            else:
                res = app.api.login_cellphone(account, pwd)
            if res.get("code") == 200:
                app.ok(t('登录成功！'))
                app.api.save_cookies()
                app.run_job(t('读取账号'), app._load_profile_quiet)
            else:
                app.error(friendly_code_message(res.get("code"),
                                                str(res.get("message") or res.get("msg") or "")))
        app.run_job(t('登录'), work)

    if email_mode:
        prompt_secret(app, t('邮箱登录 · 请输入密码：'), done)
    else:
        prompt_secret(app, t('手机号登录 · 请输入密码：'), done)


@command("login", t('登录（扫码 / 短信验证码 / 密码 / 邮箱 / Cookie）'),
         t('login [qr|sms <手机号> [验证码]|pass <手机号>|email <邮箱>|cookie [MUSIC_U]]'),
         aliases=("登录",),
         subcmds=["qr", "sms", "pass", "email", "cookie"],         params=[
             (t('（省略）'), t('等同 login qr')),
             ("qr", t('扫码登录：进入全屏二维码视图，用网易云音乐 App 扫码')),
             (t('sms <手机号> [验证码]'),
              t('短信验证码登录：不带验证码先发短信，再在程序内输入验证码')),
             (t('pass <手机号>'), t('手机号 + 密码登录，密码掩码输入且不进历史记录')),
             (t('email <邮箱>'), t('邮箱 + 密码登录')),
             ("cookie [MUSIC_U]",
              t('导入浏览器已登录的凭证：不带参数则掩码输入；'
                '也可用环境变量 NCM_MUSIC_U 或标准输入')),
         ],
         detail=[
             t('登录后才能用 mine / likes / daily / fm 以及发表评论。'),
             t('qr：视图底部实时显示等待 / 已扫码 / 成功状态；按 q 或 Esc 返回，后台仍继续等待扫码；再次 login qr 会生成新二维码并取代旧轮询。'),
             t('sms：国家码默认 86；国际号码写成 +区号 手机号（例：+852xxxxxxxx）。'),
             t('cookie：适合已经在电脑浏览器登录过、想让程序内也登录的情况。'),
             t('cookie 的三种输入方式都**不会**把凭证写进历史记录：'
               '直接执行 login cookie 会在程序内掩码输入；'
               '也可以用环境变量 NCM_MUSIC_U；或用 login cookie - 从标准输入读。'),
         ],
         examples=["login qr", "login sms 13800138000", "login sms +85212345678 123456",
                   "login pass 13800138000", "login email a@b.com",
                   "login cookie"],
         notes=[
             t('凭证保存在配置目录的 cookies.txt，请勿外传或随代码分发。'),
             t('MUSIC_U 是长期有效的登录凭证，不要直接敲在命令行里（会进 shell 历史）；'
               '用 login cookie 的掩码输入或 NCM_MUSIC_U 环境变量。'),
             t('二维码靠黑白底色区分深浅：NO_COLOR / --mono / theme mono 下无法渲染，会自动改用登录链接。'),
             t('二维码需要约 45 列 × 22 行，终端放不下时会给出链接。'),
             t('服务端要求图形验证码时终端内不便完成，请改用 qr 或 cookie。'),
         ],
         see_also=["logout", "me", "mine", "likes"])
def cmd_login(app: Application, args: List[str], raw: str) -> None:
    """login [qr|sms <手机号> [验证码]|pass <手机号>|email <邮箱>|cookie [MUSIC_U]]

    这里只做一件事：判断子命令并分发；
    每种登录方式的实现都在下面那些小函数里（行为与拆分前逐字一致）。
    """
    if app.api.logged_in and not args:
        app.warn(t('已经登录过了（先 logout 可退出当前账号）'))
        return
    mode = args[0].lower() if args else "qr"
    if mode in ("qr", "scan", t('扫码'), "qrcode"):
        _login_qr(app)
        return
    if mode in ("sms", "code", t('验证码'), t('短信')):
        _login_sms(app, args)
        return
    if mode in ("cookie", "cookies", "token", t('凭证')):
        _login_cookie(app, args)
        return
    if mode in ("pass", "phone", "password", t('手机'), t('密码')):
        _login_password(app, args)
        return
    if mode in ("email", t('邮箱')):
        _login_password(app, args, email_mode=True)
        return
    app.error(t('用法：login [qr|sms <手机号> [验证码]|pass <手机号>|email <邮箱>|cookie [MUSIC_U]]'))
    app.println(t('    详情见 help login'), "muted")


@command("logout", t('退出登录'), "logout", aliases=("登出",),
         detail=[t('调用服务端登出接口并清空本地账号信息。'),
                 t('配置目录里的 cookies.txt 会被更新为登出后的状态。')],
         examples=["logout"],
         notes=[t('当前未登录时只给提示。'), t('不接受参数。')],
         see_also=["login", "me"])
def cmd_logout(app: Application, args: List[str], raw: str) -> None:
    if not reject_extra_args(app, args, "logout"):
        return
    if not app.api.logged_in:
        app.warn(t('当前未登录'))
        return
    app.api.logout()
    app.user = {}
    app.ok(t('已退出登录'))


@command("me", t('查看账号信息'), "me", aliases=("whoami", "账号", "account"),
         detail=[t('显示昵称、UID、VIP 等级与个性签名。'),
                 t('同时提示凭证文件（cookies.txt）的保存位置。')],
         examples=["me"],
         notes=[t('未登录时提示先执行 login qr。'), t('不接受参数。')],
         see_also=["login", "logout", "mine", "likes"])
def cmd_me(app: Application, args: List[str], raw: str) -> None:
    if not reject_extra_args(app, args, "me"):
        return
    if not app.api.logged_in:
        app.warn(t('当前未登录（login qr 扫码登录）'))
        return
    data = app.api.account()
    profile = data.get("profile") or {}
    app.user = profile
    app.heading(t('{_profile_get__nickname____未知用户__} 的账号', _profile_get__nickname____未知用户__=profile.get('nickname', '未知用户')))
    vip = profile.get("vipType") or 0
    rows = [
        f"UID：{profile.get('userId', '-')}",
        f"VIP：{'VIP' + str(vip) if vip else t('普通用户')}",
        t('签名：{_slice_disp_str_profile_get__signature___or___无_____out_width_app____4_}', _slice_disp_str_profile_get__signature___or___无_____out_width_app____4_=slice_disp(str(profile.get('signature') or '（无）'), out_width(app) - 4)),
    ]
    if data.get("profile"):
        app.table(rows)
    app.println(t('cookie 已保存至 {_app_api_credential_path}',
                  _app_api_credential_path=app.api.credential_path), "muted")


# -- 界面 / 设置 ---------------------------------------------------------
