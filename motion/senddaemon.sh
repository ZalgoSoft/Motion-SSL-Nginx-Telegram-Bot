#/bin/bash
#for i in `ls -1 /var/lib/motion/tmp.*` ; do echo $i ; /etc/motion/sendmedia.sh $i; rm $i ;  done
cd /var/lib/motion/tosend/
while :
do
ls -1 /var/lib/motion/tosend
for i in `ls -1 /var/lib/motion/tosend`
 do echo $i
bash /etc/motion/sendmedia.sh /var/lib/motion/tosend/$i
done
sleep 1
done