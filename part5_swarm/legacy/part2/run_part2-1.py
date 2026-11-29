import numpy as np, json
from dataset import load_dataset
from simple_linear import LinearClassifier

X,y,map_ = load_dataset()
n = len(y)
idx = np.arange(n); np.random.shuffle(idx)
split = int(0.8*n)
Xtr,Xte,ytr,yte = X[idx[:split]],X[idx[split:]],y[idx[:split]],y[idx[split:]]
model = LinearClassifier()
model.fit(Xtr,ytr)
yp = model.predict(Xte)

acc = (yp==yte).mean()
print("Accuracy:",acc)

k=len(map_)
cm = np.zeros((k,k),int)
for t,p in zip(yte,yp): cm[p,t]+=1
json.dump({"accuracy":float(acc),"confusion":cm.tolist()},
          open("src/part2_perception_cv/vision_metrics.json","w"),indent=2)
