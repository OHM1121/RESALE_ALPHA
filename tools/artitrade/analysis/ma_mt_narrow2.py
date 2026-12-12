exec(open('narrow.py').read().split("ma=load(")[0])
ma=load('mafeat.json'); atrq=0.0021608554658513303
c4=((ma.breg<=-.09)&(ma.atr>=atrq)&(ma.b24>=0.000278)&(ma.breg<=-0.10255)).values
print("MA 4조건 건수",int(c4.sum()))
search(ma,c4,1486335,"MA 5번째 조건",minn=20)
mt=load('mtfeat2.json'); c3=((mt.b24<=-0.02759)&(mt.lbdist>=0.043)&(mt.volsurge<=2.4449533851456873)).values
print("MT 3조건 건수",int(c3.sum()))
search(mt,c3,887505,"MT 4번째 조건",minn=12)
