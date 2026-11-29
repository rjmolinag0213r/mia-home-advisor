import numpy as np

class LinearClassifier:
    """Softmax regression with SGD"""
    def __init__(self, lr=0.1, epochs=200, batch=16):
        self.lr, self.epochs, self.batch = lr, epochs, batch

    def _softmax(self,z):
        z -= z.max(1,keepdims=True)
        e = np.exp(z)
        return e/(e.sum(1,keepdims=True)+1e-9)

    def fit(self,X,y):
        n,d = X.shape
        k = y.max()+1
        self.W = np.random.randn(d,k)*0.01
        self.b = np.zeros(k)
        for _ in range(self.epochs):
            for i in range(0,n,self.batch):
                Xb, yb = X[i:i+self.batch], y[i:i+self.batch]
                P = self._softmax(Xb@self.W + self.b)
                Y = np.eye(k)[yb]
                gradW = Xb.T@(P-Y)/len(Xb)
                gradb = (P-Y).mean(0)
                self.W -= self.lr*gradW
                self.b -= self.lr*gradb

    def predict(self,X):
        return self._softmax(X@self.W + self.b).argmax(1)
