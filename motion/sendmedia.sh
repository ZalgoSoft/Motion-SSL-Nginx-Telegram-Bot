#!/bin/bash
chatId=yourid
botToken=yourbotToken
fname=$1
tempname=`mktemp -u -p  /var/lib/motion/`
mv $fname $tempname
while pgrep ffmpeg >/dev/null ; do echo ffmpeg already running ; sleep 1 ; done
nice -n 10 ffmpeg -hide_banner -loglevel warning -threads 3 -i $tempname -c:v libx264 -f mp4 -threads 3 -y $fname
if [[ $fname == *.mpg ]]
then
new_name=${fname%.*}.mp4;
mv $fname $new_name
fname=$new_name
fi
nice -n 1 curl -F chat_id=$chatId -F video=@$fname https://api.telegram.org/bot$botToken/sendVideo -F supports_streaming=TRUE -F caption=$2\ $3\ $4\ $5\ $6
#rm $fname
mv $fname /var/lib/motion/
rm $tempname