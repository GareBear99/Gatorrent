# GAT Coin Wallet 🐊

A standalone wallet application for redeeming GAT, DINO, and GATGOV tokens from the Gatorrent Egging system.

## Features

### 🎯 Core Functionality
- **Multi-token Support**: GAT, DINO, and GATGOV token management
- **Automatic Key Detection**: Hatched eggs automatically save their keys to wallet config
- **Secure Redemption**: Cryptographic validation using hash/key pairs
- **Auto-Clear Keys**: Optionally clear redemption keys after use (with backup)
- **Blockchain Integration**: Ready for real blockchain transaction integration

### 🛡️ Security Features
- **Private/Public Key Generation**: Secure wallet address generation
- **Hash-based Validation**: Server validation of redemption credentials
- **Key Backup System**: Automatic backup before clearing redeemed keys
- **Redemption Tracking**: Full transaction history and status tracking

### 📊 User Interface
- **Multi-tab Interface**: Wallet, Redemption, History, and Settings
- **Real-time Updates**: Auto-refresh every 5 seconds
- **Progress Tracking**: Visual progress bars for batch redemptions
- **Detailed Logs**: Comprehensive redemption activity logging

## Getting Started

### Prerequisites
```bash
pip install PyQt5
```

### Running the Wallet
```bash
# Method 1: Direct launch
python gat_wallet_app.py

# Method 2: Using launcher
python launch_wallet.py
```

## How It Works

### 1. Automatic Integration
When eggs hatch in the main Gatorrent application:
- Hatching credentials are automatically saved to `wallet_config.json`
- Keys become available for redemption in the wallet
- No manual intervention required

### 2. Redemption Process
1. **Detection**: Wallet detects pending hatching keys
2. **Validation**: Server validates hash/key combinations
3. **Transaction**: Blockchain transaction created for token disbursement
4. **Cleanup**: Keys are cleared (with backup) upon successful redemption

### 3. Token Types
- **GAT Tokens**: Earned from download contribution eggs (crocs)
- **DINO Tokens**: Earned from seeding contribution eggs (dinos)
- **GATGOV Tokens**: Governance tokens from staking crocs/dinos

## Configuration

### Wallet Config Structure
```json
{
  "wallet_address": "0x...",
  "pending_hatchings": {
    "hatch_hash": {
      "validation_key": "secret_key",
      "creature_type": "croc",
      "amount": 5.0,
      "timestamp": 1234567890,
      "status": "pending"
    }
  },
  "redeemed_hatchings": [],
  "auto_clear_redeemed": true,
  "backup_keys": {}
}
```

### Settings
- **Auto-Clear Keys**: Automatically clear keys after redemption (recommended)
- **Backup System**: Keeps secure backup of cleared keys
- **Refresh Rate**: 5-second auto-refresh for real-time updates

## Testing

### Adding Test Hatchings
Click "🧪 Add Test Hatching" to create demo eggs for testing redemption flow.

### Manual Redemption
1. Enter hatch hash and validation key manually
2. Click "🔓 Redeem Manually"
3. Monitor redemption log for results

### Batch Redemption
1. Click "🚀 Redeem All Pending"
2. Watch progress bar as each egg is processed
3. Review results in transaction history

## Integration with Main App

The wallet automatically integrates with your Gatorrent application:

1. **Egg Evolution**: When eggs evolve to crocs/dinos, keys are auto-saved
2. **Config Sync**: Shared configuration ensures seamless operation
3. **Real-time Updates**: Changes reflect immediately in both applications

## Troubleshooting

### Common Issues
- **Missing Keys**: Ensure eggs have fully evolved before redemption
- **Validation Errors**: Check that hash/key pairs match exactly
- **Server Connection**: Verify server is running for validation

### Key Management
- **Lost Keys**: Check backup_keys section in config
- **Duplicate Redemptions**: System prevents double-spending
- **Clear History**: Use "🗑️ Clear Redeemed Keys" to clean up

## Security Notes

### Key Storage
- Keys are stored locally in encrypted JSON format
- Backup system preserves keys even after clearing
- Never share validation keys publicly

### Blockchain Integration
- Transactions use secure hash verification
- External wallet addresses for maximum security
- Full audit trail of all redemptions

## File Structure
```
GAT_Coin/
├── gat_wallet_app.py      # Main wallet application
├── launch_wallet.py       # Launcher script
├── wallet_config.json     # Wallet configuration (created automatically)
└── README.md             # This file
```

## Support

For issues or questions:
1. Check the redemption log for error details
2. Verify all prerequisites are installed
3. Ensure Gatorrent main app is properly configured
4. Review the transaction history for successful redemptions

---

**Note**: This wallet integrates seamlessly with the Gatorrent Egging system. Make sure both applications are in the same directory structure for automatic key detection to work properly.