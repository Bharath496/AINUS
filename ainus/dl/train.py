"""Small synthetic sequence experiment; not a production model."""
from pathlib import Path
import torch
from torch import nn
from .sequence import LSTMAutoencoder

def main():
    torch.manual_seed(42)
    model=LSTMAutoencoder()
    optimizer=torch.optim.Adam(model.parameters(),lr=1e-3)
    loss_fn=nn.MSELoss()
    normal=torch.randn(256,32,5)*.15
    for epoch in range(8):
        optimizer.zero_grad()
        loss=loss_fn(model(normal),normal)
        loss.backward(); optimizer.step()
        print(f"epoch={epoch+1} reconstruction_loss={loss.item():.5f}")
    Path("artifacts").mkdir(exist_ok=True)
    torch.save(model.state_dict(),"artifacts/ainus_lstm_autoencoder.pt")
    print("Saved experimental model; calibrate on representative plant data.")

if __name__=="__main__": main()
