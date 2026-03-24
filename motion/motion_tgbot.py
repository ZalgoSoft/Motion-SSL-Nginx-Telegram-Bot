#!/usr/bin/env python
# pylint: disable=C0116,W0613
# vim: syntax=python ts=4 sw=4 sts=4 sr noet
"""
Telegram Bot for webcam management with motion detection and PTZ controls.
"""
import json
import html
import logging
import traceback
import os
import tempfile
from functools import wraps
from subprocess import Popen, PIPE
from datetime import datetime
import pytz

from telegram.ext import Updater, CommandHandler, MessageHandler, CallbackContext, Filters
from telegram import Update, ParseMode, ChatAction, ForceReply

# Configuration
CONFIG = {
    'BOT_TOKEN': '1234',
    'AUTHORIZED_USERS': [1234],  # List of authorized user IDs
    'TIMEZONE': 'Asia/Irkutsk',
    'LOG_LEVEL': logging.DEBUG,
    'DEFAULT_CHAT_ACTION_DURATION': 1,
    'TIMER_INTERVAL': 15,  # seconds
    'COMMAND_TIMEOUT': 300,  # seconds for command execution,
    'TEMP_DIR': '/tmp/telegram_bot',  # Directory for temporary files
}

# Initialize logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=CONFIG['LOG_LEVEL'])
logger = logging.getLogger(__name__)

# Create temp directory if not exists
os.makedirs(CONFIG['TEMP_DIR'], exist_ok=True)

# Decorators
def restricted_access(func):
    """Restrict access to authorized users only."""
    @wraps(func)
    def wrapped(update, context, *args, **kwargs):
        # Игнорируем сообщения от самого бота
        logger.warning("!!!!!!!!!!!!!")
        logger.warning(
            f"!!!!!!!!!!!!!!!!!!!!!!!!!!!!update.effective_user.id={update.effective_user.id}, "
            f"context.bot.id={context.bot.id}")
#        if update.effective_user.id == context.bot.id:
#            return
        user_id = update.effective_user.id
        if user_id not in CONFIG['AUTHORIZED_USERS']:
            log_unauthorized_access(update)
            return
        return func(update, context, *args, **kwargs)
    return wrapped

def send_typing_action(func):
    """Send typing action while processing command."""
    @wraps(func)
    def wrapped(update, context, *args, **kwargs):
        context.bot.send_chat_action(
            chat_id=update.effective_chat.id,
            action=ChatAction.TYPING)
        return func(update, context, *args, **kwargs)
    return wrapped

# Helper functions
def log_unauthorized_access(update: Update):
    """Log unauthorized access attempts."""
    user = update.effective_user
    logger.warning(
        f"Unauthorized access attempt by user_id={user.id}, "
        f"username={user.username}, first_name={user.first_name}, "
        f"text='{update.message.text}'")

def run_command(command: str) -> tuple:
    """Execute shell command and return (return_code, output)."""
    logger.debug(f"Executing command: {command}")
    try:
        process = Popen(command, shell=True, stdout=PIPE, stderr=PIPE)
        stdout, stderr = process.communicate(timeout=CONFIG['COMMAND_TIMEOUT'])
        output = stdout.decode('utf-8').strip() if stdout else ''
        error_output = stderr.decode('utf-8').strip() if stderr else ''

        logger.debug(f"Command output: {output}")
        if error_output:
            logger.error(f"Command error: {error_output}")

        return (process.returncode, output, error_output)
    except Exception as e:
        logger.error(f"Command execution failed: {str(e)}")
        return (-1, '', str(e))

def send_long_message(update: Update, context: CallbackContext, text: str):
    """Send long messages split into chunks."""
    for i in range(0, len(text), 4096):
        update.message.reply_html(text=f'<pre>{html.escape(text[i:i+4096])}</pre>')

def current_time() -> str:
    """Get current time in configured timezone."""
    tz = pytz.timezone(CONFIG['TIMEZONE'])
    return datetime.now(tz).strftime('%Y-%m-%d %H:%M:%S %Z')

def enchance_video(input_path: str, output_path: str) -> tuple:
    """
    Enhance video using ffmpeg with brightness, contrast and auto balance adjustments.

    Args:
        input_path: Path to input video file
        output_path: Path to save enchanced video

    Returns:
        tuple: (return_code, output, error)
    """
    # FFmpeg command to enchance video
    # -eq: equalizer filter for brightness/contrast
    # -vf: video filter with color adjustments
    cmd = (
        f"ffmpeg -hide_banner -i {input_path} "
#        f"-vf \"format=yuv444p,lutyuv=y='pow((val+10)/255,0.5)*255',noise=c0s=10:c0f=u\" "
        f"-vf \"format=yuv444p,lutyuv=y='if(between(val,0,14),16.0+val*2.0,32.0+val/1.1434978)',noise=c0s=10:c0f=u\" "
#        f"-vf \"format=yuv444p,lutyuv=y='cos((23.0-val)/77.0)*(43.0)+val*0.15+val',noise=c0s=10:c0f=u\" "
        f"-c:a copy {output_path} -y"
    )
    return run_command(cmd)

# Command handlers
@restricted_access
@send_typing_action
def start(update: Update, context: CallbackContext) -> None:
    """Send welcome message."""
    user = update.effective_user
    update.message.reply_markdown_v2(
        fr'👋 Hi {user.mention_markdown_v2()}\!',
        reply_markup=ForceReply(selective=True))

@restricted_access
@send_typing_action
def service_control(update: Update, context: CallbackContext, service: str, action: str) -> None:
    """Control system services (generic handler)."""
    emoji = '🟢' if action == 'start' else '🔴'
    cmd = f'systemctl {action} {service}; sleep 3; ps ax | grep {service}'
    if service == 'motion' and action == 'stop':
        cmd += '; systemctl disable motion'
    if service == 'motion' and action == 'start':
        cmd += '; systemctl enable motion'
    rc, output, error = run_command(cmd)

    if rc == 0:
        update.message.reply_html(f'{emoji} {service} {action}ed\n<pre>{html.escape(output)}</pre>')
        # Обновляем закрепленное сообщение после изменения статуса сервиса
        current_jobs = context.job_queue.get_jobs_by_name("uptime")
        for job in current_jobs:
            try:
                # Просто вызываем функцию обновления с правильными параметрами
                rc_uptime, uptime_output, _ = run_command('uptime')
                rc_motion, motion_status, _ = run_command('systemctl is-active motion')
                rc_nginx, nginx_status, _ = run_command('systemctl is-active nginx')

                motion_emoji = '🟢' if rc_motion == 0 else '🔴'
                nginx_emoji = '🟢' if rc_nginx == 0 else '🔴'

                if rc_uptime == 0:
                    context.bot.edit_message_text(
                        chat_id=job.context['chat_id'],
                        message_id=job.context['pinnedmessage_id'],
                        text=f'⏱ {current_time()}\n{uptime_output}\n\n{motion_emoji} motion: {motion_status}\n{nginx_emoji} nginx: {nginx_status}')
            except Exception as e:
                logger.error(f"Failed to update pinned message after service control: {str(e)}")
    else:
        update.message.reply_html(f'❌ Failed to {action} {service}\n<pre>{html.escape(error)}</pre>')

@restricted_access
@send_typing_action
def status(update: Update, context: CallbackContext) -> None:
    """Send system status information."""
    commands = [
        ('System Info', 'free; uptime; uname -a'),
        ('Disk Usage', 'df -h'),
        ('Processes', 'ps axwwfu'),
        ('Top Processes', 'top -n1 -b -o "%CPU"'),
        ('Network', 'netstat -anp | egrep -iv "unix"')
    ]

    for title, cmd in commands:
        context.bot.send_chat_action(
            chat_id=update.effective_chat.id,
            action=ChatAction.TYPING)

        rc, output, error = run_command(cmd)
        if rc == 0:
            send_long_message(update, context, f'📊 {title}\n{output}')
        else:
            update.message.reply_html(f'❌ Failed to get {title}\n<pre>{html.escape(error)}</pre>')

@restricted_access
def ptz_control(update: Update, context: CallbackContext, direction: str) -> None:
    """Control PTZ camera movements."""
    direction_map = {
        'up': 'up',
        'down': 'down',
        'left': 'left',
        'right': 'right',
        'center': 'center'
    }
    emoji_map = {
        'up': '⬆️',
        'down': '⬇️',
        'left': '⬅️',
        'right': '➡️',
        'center': '⏺'
    }

    if direction not in direction_map:
        update.message.reply_text('❌ Invalid direction')
        return

    cmd = f"/etc/motion/ptz_control {direction_map[direction]}"
    rc, output, error = run_command(cmd)

    if rc == 0:
        update.message.reply_text(f'{emoji_map[direction]} Camera moved {direction}')
    else:
        update.message.reply_html(f'❌ Failed to move camera\n<pre>{html.escape(error)}</pre>')

@restricted_access
def getcurrentvideo(update: Update, context: CallbackContext) -> None:
    """Get current video from webcam."""
    context.bot.send_chat_action(
        chat_id=update.effective_chat.id,
        action=ChatAction.UPLOAD_VIDEO)

    rc, output, error = run_command('/etc/motion/grabvideoondemand.sh')
    if rc != 0:
        update.message.reply_html(f'❌ Failed to get video\n<pre>{html.escape(error)}</pre>')

@restricted_access
@send_typing_action
def enchance_video_command(update: Update, context: CallbackContext) -> None:
    """Enhance video from replied message with brightness and contrast adjustments."""
    if not update.message.reply_to_message:
        update.message.reply_text('❌ Please reply to a message containing a video')
        return

    replied_message = update.message.reply_to_message
    if not replied_message.video:
        update.message.reply_text('❌ The replied message does not contain a video')
        return

    # Send typing action
    context.bot.send_chat_action(
        chat_id=update.effective_chat.id,
        action=ChatAction.UPLOAD_VIDEO)

    try:
        # Download the video
        video_file = replied_message.video.get_file()
        with tempfile.NamedTemporaryFile(dir=CONFIG['TEMP_DIR'], suffix='.mp4', delete=False) as temp_input:
            input_path = temp_input.name

        with tempfile.NamedTemporaryFile(dir=CONFIG['TEMP_DIR'], suffix='.mp4', delete=False) as temp_output:
            output_path = temp_output.name

        # Download video
        video_file.download(input_path)
        logger.info(f"Downloaded video to {input_path}")

        # Enhance video
        update.message.reply_text('🎬 Enhancing video...')
        rc, output, error = enchance_video(input_path, output_path)

        if rc == 0 and os.path.exists(output_path):
            # Send enchanced video
            with open(output_path, 'rb') as video_file:
                update.message.reply_video(
                    video=video_file,
                    caption='✨ Enhanced video with improved brightness and contrast',
                    reply_to_message_id=replied_message.message_id
                )
            logger.info("Enhanced video sent successfully")
        else:
            update.message.reply_text(f'❌ Failed to enchance video\nError: {error}')
            logger.error(f"Video enchancement failed: {error}")

    except Exception as e:
        error_msg = f'❌ Error processing video: {str(e)}'
        update.message.reply_text(error_msg)
        logger.error(f"Video processing error: {str(e)}")
        logger.error(traceback.format_exc())

    finally:
        # Cleanup temporary files
        try:
            if 'input_path' in locals() and os.path.exists(input_path):
                os.unlink(input_path)
            if 'output_path' in locals() and os.path.exists(output_path):
                os.unlink(output_path)
        except Exception as e:
            logger.error(f"Error cleaning up temp files: {str(e)}")

@restricted_access
@send_typing_action
def help_command(update: Update, context: CallbackContext) -> None:
    """Show help message."""
    help_text = """
📚 Available commands:
/start - Start interaction
/status - Show system status
/startmotion - Start motion service
/stopmotion - Stop motion service
/startnginx - Start nginx service
/stopnginx - Stop nginx service
/up, /down, /left, /right, /center - PTZ controls
/getcurrentvideo - Get current video
/enchancevideo - Enhance video from replied message (brightness/contrast)
/timer - Start status timer

✨ Video Enhancement:
Reply to a video message with /enchancevideo to improve brightness and contrast
"""
    update.message.reply_text(help_text)

def pinned_uptime_refresh(context: CallbackContext) -> None:
    """Refresh pinned uptime message."""
    job = context.job
    rc, output, error = run_command('uptime')

    # Добавляем проверку статусов сервисов
    rc_motion, motion_status, _ = run_command('systemctl is-active motion')
    rc_nginx, nginx_status, _ = run_command('systemctl is-active nginx')

    motion_emoji = '🟢' if rc_motion == 0 else '🔴'
    nginx_emoji = '🟢' if rc_nginx == 0 else '🔴'

    if rc == 0:
        try:
            context.bot.edit_message_text(
                chat_id=job.context['chat_id'],
                message_id=job.context['pinnedmessage_id'],
                text=f'⏱ {current_time()}\n{output}\n\n{motion_emoji} motion: {motion_status}\n{nginx_emoji} nginx: {nginx_status}')
        except Exception as e:
            logger.error(f"Failed to update pinned message: {str(e)}")
    else:
        logger.error(f"Failed to get uptime: {error}")

def handle_timer_command(context: CallbackContext, chat_id: int):
    """Логика обработки команды /timer, которую можно вызвать и при старте"""
    # Удаляем существующие задания
    current_jobs = context.job_queue.get_jobs_by_name("uptime")
    for job in current_jobs:
        job.schedule_removal()

    # Получаем uptime
    rc, output, error = run_command('uptime')
    if rc != 0:
        context.bot.send_message(
            chat_id=chat_id,
            text=f'❌ Failed to get uptime\n<pre>{html.escape(error)}</pre>',
            parse_mode=ParseMode.HTML)
        return

    # Добавляем проверку статусов сервисов
    rc_motion, motion_status, _ = run_command('systemctl is-active motion')
    rc_nginx, nginx_status, _ = run_command('systemctl is-active nginx')

    motion_emoji = '🟢' if rc_motion == 0 else '🔴'
    nginx_emoji = '🟢' if rc_nginx == 0 else '🔴'

    # Отправляем и закрепляем сообщение
    message = context.bot.send_message(
        chat_id=chat_id,
        text=f'⏱ {current_time()}\n{output}\n\n{motion_emoji} motion: {motion_status}\n{nginx_emoji} nginx: {nginx_status}')

    try:
        context.bot.pin_chat_message(chat_id, message.message_id)
    except Exception as e:
        logger.error(f"Failed to pin message: {str(e)}")
        context.bot.send_message(chat_id, '❌ Failed to pin message')
        return

    # Запускаем периодическое обновление
    context.job_queue.run_repeating(
        pinned_uptime_refresh,
        CONFIG['TIMER_INTERVAL'],
        context={
            'chat_id': chat_id,
            'pinnedmessage_id': message.message_id
        },
        name="uptime")

    return message

@restricted_access
def callback_timer_pinned_uptime_refresh(update: Update, context: CallbackContext) -> None:
    """Обработчик команды /timer"""
    handle_timer_command(context, update.effective_chat.id)
    update.message.reply_text('✅ Timer started')


def error_handler(update: Update, context: CallbackContext) -> None:
    """Log errors and send notification to admin."""
    logger.error("Exception while handling update:", exc_info=context.error)

    tb_list = traceback.format_exception(None, context.error, context.error.__traceback__)
    tb_string = ''.join(tb_list)

    update_str = update.to_dict() if isinstance(update, Update) else str(update)
    message = (
        f"⚠️ Exception while handling update\n"
        f"<pre>update = {html.escape(json.dumps(update_str, indent=2, ensure_ascii=False))}</pre>\n\n"
        f"<pre>context.chat_data = {html.escape(str(context.chat_data))}</pre>\n\n"
        f"<pre>context.user_data = {html.escape(str(context.user_data))}</pre>\n\n"
        f"<pre>{html.escape(tb_string)}</pre>")

    # Send to all authorized users
    for user_id in CONFIG['AUTHORIZED_USERS']:
        try:
            context.bot.send_message(
                chat_id=user_id,
                text=message,
                parse_mode=ParseMode.HTML)
        except Exception as e:
            logger.error(f"Failed to send error notification to {user_id}: {str(e)}")

def message_logger(update: Update, context: CallbackContext) -> None:
    """Log all incoming messages."""
    user = update.effective_user
    logger.info(
        f"Message from user_id={user.id}, username={user.username}, "
        f"first_name={user.first_name}: {update.message.text}")

    if user.id not in CONFIG['AUTHORIZED_USERS']:
        log_unauthorized_access(update)
        return

    update.message.reply_text('🤖 Command not recognized. Type /help for available commands.')

def setup_dispatcher(dispatcher):
    """Setup all handlers."""
    # Command handlers
    dispatcher.add_handler(CommandHandler("start", start))
    dispatcher.add_handler(CommandHandler("startmotion", lambda u,c: service_control(u,c,'motion','start')))
    dispatcher.add_handler(CommandHandler("stopmotion", lambda u,c: service_control(u,c,'motion','stop')))
    dispatcher.add_handler(CommandHandler("startnginx", lambda u,c: service_control(u,c,'nginx','start')))
    dispatcher.add_handler(CommandHandler("stopnginx", lambda u,c: service_control(u,c,'nginx','stop')))
    dispatcher.add_handler(CommandHandler("status", status))
    dispatcher.add_handler(CommandHandler("help", help_command))
    dispatcher.add_handler(CommandHandler("getcurrentvideo", getcurrentvideo))
    dispatcher.add_handler(CommandHandler("enchancevideo", enchance_video_command))
    dispatcher.add_handler(CommandHandler("timer", callback_timer_pinned_uptime_refresh))

    # PTZ controls
    dispatcher.add_handler(CommandHandler("up", lambda u,c: ptz_control(u,c,'up')))
    dispatcher.add_handler(CommandHandler("down", lambda u,c: ptz_control(u,c,'down')))
    dispatcher.add_handler(CommandHandler("left", lambda u,c: ptz_control(u,c,'left')))
    dispatcher.add_handler(CommandHandler("right", lambda u,c: ptz_control(u,c,'right')))
    dispatcher.add_handler(CommandHandler("center", lambda u,c: ptz_control(u,c,'center')))

    # Message handler
    dispatcher.add_handler(MessageHandler(Filters.all, message_logger))

    # Error handler
    dispatcher.add_error_handler(error_handler)

def start_timer(dispatcher):
    """Start timer on bot startup."""
    def callback(context):
       # Запускаем таймер сразу после старта для первого авторизованного пользователя
       if CONFIG['AUTHORIZED_USERS']:
          try:
             handle_timer_command(context, CONFIG['AUTHORIZED_USERS'][0])
             logger.info("Timer started automatically on bot startup")
          except Exception as e:
             logger.error(f"Failed to start timer on bot startup: {str(e)}")

    dispatcher.job_queue.run_once(callback, 0)

def main() -> None:
    """Start the bot."""
    updater = Updater(CONFIG['BOT_TOKEN'])
    dispatcher = updater.dispatcher

    setup_dispatcher(dispatcher)
    start_timer(dispatcher)

    updater.start_polling()
    logger.info("Bot started and polling...")
    updater.idle()

if __name__ == '__main__':
    main()