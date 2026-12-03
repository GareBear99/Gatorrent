# Client ID Recovery System - 16-Word Phrase Backup

## Implementation notes (historical — not verified end-to-end)

### **1. System Overview**
- **Client ID** linked to unique **client key**
- **16-word recovery phrase** generated for first 24 hours
- **24-hour expiry** window to use recovery phrase
- **Wallet balances** (DINO/CROC) retrievable via phrase
- **Stored in 250MB partition** with client data

### **2. Recovery Phrase Generation**
```python
# New client connects → Auto-generates 16-word phrase
recovery_phrase = "abandon ability able about above absent absorb abstract absurd abuse access accident account accuse achieve acid"
```

**Features:**
- ✅ 16 words from BIP39-style word list
- ✅ Unique per client ID
- ✅ Expires exactly 24 hours after generation
- ✅ Stored securely in client's 250MB partition

### **3. Database Schema**
```sql
-- In each client's partition database
CREATE TABLE client_recovery (
    client_id TEXT PRIMARY KEY,
    recovery_phrase TEXT,
    recovery_phrase_expires REAL,  -- 24-hour timestamp
    client_key_backup TEXT,
    created_at REAL
);

CREATE TABLE token_balances (
    client_id TEXT PRIMARY KEY,
    dino_balance INTEGER DEFAULT 0,
    croc_balance INTEGER DEFAULT 0,
    total_eggs_hatched INTEGER DEFAULT 0,
    last_updated REAL
);
```

### **4. Usage Scenarios**

#### **New Client Registration**
```python
# Client connects for first time
connect_clean_client("NEW-CLIENT-001", "secure_key_abc", "192.168.1.100", 8000, 4000)

# Output:
🔐 Recovery phrase generated for NEW-CLIENT-001 (expires in 24 hours)
   Phrase: abandon ability able about above absent absorb abstract absurd abuse access accident account accuse achieve acid
   ⚠️ Save this phrase to recover wallet balances!
```

#### **Recovery Process**
```python
# User inputs their 16-word phrase
recovery_result = recover_client_from_phrase("abandon ability able about above absent absorb abstract absurd abuse access accident account accuse achieve acid")

# Returns:
{
    'success': True,
    'client_id': 'NEW-CLIENT-001',
    'client_key': 'secure_key_abc',
    'dino_balance': 150,
    'croc_balance': 75,
    'eggs_hatched': 12,
    'expires_in_hours': 18.5,
    'message': 'Client NEW-CLIENT-001 recovered! Wallet balances restored.'
}
```

#### **Client ID Change**
```python
# Change ID and get new 24-hour recovery phrase
change_result = change_client_id_with_recovery("OLD-CLIENT", "NEW-CLIENT")

# Returns new recovery phrase valid for 24 hours
{
    'success': True,
    'recovery_phrase': 'ancient anger angle angry animal ankle announce annual...',
    'expires_in_hours': 24,
    'dino_balance': 150,
    'croc_balance': 75
}
```

### **5. Security Features**

- ✅ **24-Hour Expiry**: Phrases automatically expire to prevent long-term exposure
- ✅ **Partition Isolation**: Each client's recovery data stored in their own 250MB space
- ✅ **Client Key Backup**: Original client key stored with recovery data
- ✅ **Balance Verification**: All DINO/CROC balances linked to authenticated partitions
- ✅ **No Network Exposure**: Recovery phrases stored locally in partitions

### **6. Recovery Flow**

```
1. New client connects → Recovery phrase generated (24-hour window)
2. Client saves 16-word phrase securely
3. Client changes ID or loses access → Uses recovery phrase
4. System searches all partitions for matching phrase
5. If found + not expired → Client ID, key, and balances restored
6. If expired → Access denied, phrase invalid
```

### **7. Token Distribution Integration**

- **Egg Hatching**: Tokens sent to provider's authenticated Client ID
- **250MB Partition**: All balances stored in provider's partition
- **Recovery Access**: Provider can recover balances with their 16-word phrase
- **Consensus Validation**: All transactions verified via Client ID + Key authentication

## 🎯 **Key Benefits**

1. **Self-Custody**: Users control their recovery phrase like crypto wallets
2. **Time-Limited**: 24-hour window prevents phrase misuse
3. **Balance Recovery**: Full DINO/CROC wallet restoration
4. **ID Flexibility**: Change Client IDs while preserving balances
5. **Partition Security**: Each client's data isolated in 250MB space

The system ensures users can always recover their wallet balances and Client ID access using their 16-word recovery phrase within the 24-hour window after any ID change or new account creation.