"""Optional LSTM autoencoder for multivariate sensor sequences."""
try:
    import torch
    from torch import nn
except ImportError as exc:
    raise ImportError("Install the deep-learning extra: pip install -e '.[deep-learning]'") from exc

class LSTMAutoencoder(nn.Module):
    def __init__(self,features=5,hidden=32,latent=12):
        super().__init__()
        self.encoder=nn.LSTM(features,hidden,batch_first=True)
        self.to_latent=nn.Linear(hidden,latent)
        self.from_latent=nn.Linear(latent,hidden)
        self.decoder=nn.LSTM(hidden,hidden,batch_first=True)
        self.output=nn.Linear(hidden,features)

    def forward(self,sequence):
        _,(hidden,_)=self.encoder(sequence)
        latent=self.to_latent(hidden[-1])
        repeated=self.from_latent(latent).unsqueeze(1).repeat(1,sequence.size(1),1)
        decoded,_=self.decoder(repeated)
        return self.output(decoded)
