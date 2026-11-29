import numpy as np
from PIL import Image
from glob import glob

def load_dataset(path="data/vision/objects/*.png", size=24):
    files = glob(path)
    X, y = [], []
    label_map = {"package":0,"person":1,"door":2}
    for f in files:
        cls = f.split("/")[-1].split("_")[0]
        if cls not in label_map: continue
        img = Image.open(f).convert("L").resize((size,size))
        arr = np.asarray(img,dtype=np.float32)/255.0
        X.append(arr.flatten())
        y.append(label_map[cls])
    return np.array(X), np.array(y), label_map
