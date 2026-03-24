#!/bin/bash
chatId=yourid
botToken=yourbotToken
fname=$1
tempname=`mktemp -u -p  /var/lib/motion/`
curl http://127.0.0.1:8081/1/stream -m 5 -o $tempname
#nice -n 1 ffmpeg -hide_banner -loglevel warning -r 1  -i $tempname -r 5 -c:v libx264 -f mp4 -y ${tempname}.mp4
nice -n 10 ffmpeg -hide_banner -loglevel warning -threads 3 -i $tempname -c:v libx264 -f mp4 -threads 3 -y ${tempname}.mp4
nice -n 5 curl -F chat_id=$chatId -F video=@${tempname}.mp4 https://api.telegram.org/bot$botToken/sendVideo -F supports_streaming=TRUE -F caption="`date`"
rm ${tempname}.mp4
rm $tempname