#!/bin/bash
while :
do
/etc/motion/sendmessage.sh "Starting bot at `date`"
python3 /etc/motion/motion_tgbot.py
sleep 1
done