#!/usr/bin/env python3
"""
Economics Audit and Validation Script
Verify all economic calculations for consistency across the system
"""

import math
import json
import sys
import os
import time

# Add parent directory for imports
sys.path.append(os.path.dirname(os.path.dirname(__file__)))

from dino_croc_economics import DinoEconomicsEngine
from blockchain_integration import GATBlockchainIntegration


class EconomicsAuditor:
    """Audit and validate economic calculations"""
    
    def __init__(self):
        self.economics_engine = DinoEconomicsEngine({})
        self.blockchain_config = {
            'rpc_url': 'http://localhost:8545',
            'chain_id': 1337,
            'vps_wallet': '0x' + 'v' * 39 + '1'
        }
        self.blockchain = GATBlockchainIntegration(self.blockchain_config)
        
        # Economic constants for validation
        self.expected_constants = {
            'vps_burnage_percentage': 0.1133,  # 11.33%
            'max_vps_siphon_percentage': 0.02,  # 2%
            'max_vps_siphon_absolute_mbps': 5.0,  # 5 Mbps
            'egging_multiplier_range': (1.0, 3.0),  # 1x to 3x
            'exchange_rates': {
                'DINO_TO_GAT': 1.0,
                'CROC_TO_GAT': 2.5,
                'GREEN_EGG_TO_GAT': 0.1
            }
        }
    
    def audit_vps_burnage_calculations(self) -> dict:
        """Audit VPS burnage power calculations"""
        print("🔍 Auditing VPS Burnage Calculations...")
        
        # Test scenario: Client with various bandwidth rates
        test_scenarios = [
            {'upload': 1.0, 'download': 2.0, 'description': 'Low bandwidth'},
            {'upload': 5.0, 'download': 10.0, 'description': 'Medium bandwidth'},
            {'upload': 20.0, 'download': 30.0, 'description': 'High bandwidth'},
            {'upload': 100.0, 'download': 150.0, 'description': 'Very high bandwidth'}
        ]
        
        results = []
        
        for scenario in test_scenarios:
            # Calculate earnings for 1 hour
            upload_dino = scenario['upload'] * self.economics_engine.dino_rates['upload_per_mb']
            download_dino = scenario['download'] * self.economics_engine.dino_rates['download_per_mb']
            continuous_dino = (scenario['upload'] + scenario['download']) * 0.001 * 0.001  # 0.001% rate
            
            gross_dino = upload_dino + download_dino + continuous_dino
            burnage_power = gross_dino * self.economics_engine.vps_metrics['burnage_power_percentage']
            net_dino = gross_dino - burnage_power
            
            # Validate burnage percentage
            expected_burnage_percentage = self.expected_constants['vps_burnage_percentage']
            actual_burnage_percentage = burnage_power / gross_dino if gross_dino > 0 else 0
            
            burnage_correct = abs(actual_burnage_percentage - expected_burnage_percentage) < 0.0001
            
            result = {
                'scenario': scenario['description'],
                'bandwidth': f"{scenario['upload']}↑ / {scenario['download']}↓ MB/s",
                'gross_dino': gross_dino,
                'burnage_power': burnage_power,
                'net_dino': net_dino,
                'burnage_percentage': actual_burnage_percentage * 100,
                'expected_percentage': expected_burnage_percentage * 100,
                'burnage_calculation_correct': burnage_correct
            }
            
            results.append(result)
        
        return {
            'test_name': 'VPS Burnage Calculations',
            'expected_burnage_percentage': expected_burnage_percentage * 100,
            'results': results,
            'all_correct': all(r['burnage_calculation_correct'] for r in results)
        }
    
    def audit_vps_siphon_calculations(self) -> dict:
        """Audit VPS siphon system calculations"""
        print("🔍 Auditing VPS Siphon Calculations...")
        
        # Test client registration
        test_client = "audit_test_client"
        self.economics_engine.register_client(test_client)
        
        siphon_test_scenarios = [
            {'percentage': 0.0, 'bandwidth': 10.0, 'description': 'No siphon'},
            {'percentage': 1.0, 'bandwidth': 10.0, 'description': '1% siphon'},
            {'percentage': 2.0, 'bandwidth': 10.0, 'description': '2% siphon (max)'},
            {'percentage': 3.0, 'bandwidth': 10.0, 'description': '3% siphon (capped at 2%)'},
            {'percentage': 2.0, 'bandwidth': 300.0, 'description': '2% of high bandwidth (should cap at 5 Mbps)'}
        ]
        
        results = []
        
        for scenario in siphon_test_scenarios:
            # Set siphon percentage
            siphon_result = self.economics_engine.set_client_vps_siphon(test_client, scenario['percentage'])
            
            # Set bandwidth
            self.economics_engine.update_bandwidth_metrics(test_client, scenario['bandwidth']/2, scenario['bandwidth']/2)
            
            # Calculate actual siphon rate
            actual_siphon_rate = self.economics_engine.calculate_client_siphon_rate(test_client)
            
            # Calculate expected values
            max_allowed_percentage = self.expected_constants['max_vps_siphon_percentage']
            capped_percentage = min(scenario['percentage'], max_allowed_percentage * 100)
            expected_siphon_rate = min(scenario['bandwidth'] * (capped_percentage / 100), 
                                     self.expected_constants['max_vps_siphon_absolute_mbps'])
            
            # Calculate egging multiplier
            egging_multiplier = siphon_result.get('egging_power_multiplier', 1.0)
            expected_multiplier = 1.0 + (2.0 * (capped_percentage / (max_allowed_percentage * 100)))
            
            siphon_rate_correct = abs(actual_siphon_rate - expected_siphon_rate) < 0.001
            multiplier_correct = abs(egging_multiplier - expected_multiplier) < 0.01
            
            result = {
                'scenario': scenario['description'],
                'input_percentage': scenario['percentage'],
                'capped_percentage': capped_percentage,
                'bandwidth_mbps': scenario['bandwidth'],
                'expected_siphon_rate': expected_siphon_rate,
                'actual_siphon_rate': actual_siphon_rate,
                'expected_egging_multiplier': expected_multiplier,
                'actual_egging_multiplier': egging_multiplier,
                'siphon_rate_correct': siphon_rate_correct,
                'multiplier_correct': multiplier_correct
            }
            
            results.append(result)
        
        return {
            'test_name': 'VPS Siphon Calculations',
            'max_percentage': max_allowed_percentage * 100,
            'max_absolute_mbps': self.expected_constants['max_vps_siphon_absolute_mbps'],
            'egging_multiplier_range': self.expected_constants['egging_multiplier_range'],
            'results': results,
            'all_siphon_rates_correct': all(r['siphon_rate_correct'] for r in results),
            'all_multipliers_correct': all(r['multiplier_correct'] for r in results)
        }
    
    def audit_token_exchange_rates(self) -> dict:
        """Audit token exchange rates for blockchain conversion"""
        print("🔍 Auditing Token Exchange Rates...")
        
        # Test token conversion scenarios
        test_conversions = [
            {'dino': 10.0, 'croc': 5.0, 'green_egg': 50.0, 'description': 'Mixed tokens'},
            {'dino': 100.0, 'croc': 0.0, 'green_egg': 0.0, 'description': 'Only DINO'},
            {'dino': 0.0, 'croc': 20.0, 'green_egg': 0.0, 'description': 'Only CROC'},
            {'dino': 0.0, 'croc': 0.0, 'green_egg': 100.0, 'description': 'Only Green Eggs'},
        ]
        
        results = []
        
        for scenario in test_conversions:
            # Calculate expected GAT equivalent
            expected_gat = (
                scenario['dino'] * self.expected_constants['exchange_rates']['DINO_TO_GAT'] +
                scenario['croc'] * self.expected_constants['exchange_rates']['CROC_TO_GAT'] +
                scenario['green_egg'] * self.expected_constants['exchange_rates']['GREEN_EGG_TO_GAT']
            )
            
            # Get blockchain exchange rates
            blockchain_gat = (
                scenario['dino'] * self.blockchain.exchange_rates['DINO_TO_GAT'] +
                scenario['croc'] * self.blockchain.exchange_rates['CROC_TO_GAT'] +
                scenario['green_egg'] * self.blockchain.exchange_rates['GREEN_EGG_TO_GAT']
            )
            
            rates_match = abs(expected_gat - blockchain_gat) < 0.001
            
            result = {
                'scenario': scenario['description'],
                'tokens': {
                    'DINO': scenario['dino'],
                    'CROC': scenario['croc'],
                    'GREEN_EGG': scenario['green_egg']
                },
                'expected_gat_equivalent': expected_gat,
                'blockchain_gat_equivalent': blockchain_gat,
                'rates_consistent': rates_match
            }
            
            results.append(result)
        
        return {
            'test_name': 'Token Exchange Rates',
            'expected_rates': self.expected_constants['exchange_rates'],
            'blockchain_rates': self.blockchain.exchange_rates,
            'results': results,
            'all_rates_consistent': all(r['rates_consistent'] for r in results)
        }
    
    def audit_egging_power_multipliers(self) -> dict:
        """Audit egging power multiplier calculations"""
        print("🔍 Auditing Egging Power Multipliers...")
        
        test_client = "egging_test_client"
        self.economics_engine.register_client(test_client, "premium_2")  # Premium client
        
        # Test different siphon levels and their effect on egging
        test_scenarios = [
            {'siphon_percentage': 0.0, 'base_eggs': 10.0},
            {'siphon_percentage': 0.5, 'base_eggs': 10.0},
            {'siphon_percentage': 1.0, 'base_eggs': 10.0},
            {'siphon_percentage': 1.5, 'base_eggs': 10.0},
            {'siphon_percentage': 2.0, 'base_eggs': 10.0},
        ]
        
        results = []
        
        for scenario in test_scenarios:
            # Set VPS siphon
            self.economics_engine.set_client_vps_siphon(test_client, scenario['siphon_percentage'])
            
            # Award green eggs
            awarded_eggs = self.economics_engine.award_green_eggs(test_client, 'node_connection', scenario['base_eggs'])
            
            # Get multipliers
            siphon_multiplier = self.economics_engine.active_clients.get(test_client, {}).get('egging_power_multiplier', 1.0)
            balance = self.economics_engine.db.get_token_balance(test_client)
            premium_multiplier = balance.premium_multiplier if balance else 1.0
            
            # Calculate expected values
            max_percentage = self.expected_constants['max_vps_siphon_percentage'] * 100
            capped_percentage = min(scenario['siphon_percentage'], max_percentage)
            expected_siphon_multiplier = 1.0 + (2.0 * (capped_percentage / max_percentage))
            expected_total = scenario['base_eggs'] * expected_siphon_multiplier * premium_multiplier
            
            multiplier_correct = abs(siphon_multiplier - expected_siphon_multiplier) < 0.01
            total_correct = abs(awarded_eggs - expected_total) < 0.01
            
            result = {
                'siphon_percentage': scenario['siphon_percentage'],
                'base_eggs': scenario['base_eggs'],
                'expected_siphon_multiplier': expected_siphon_multiplier,
                'actual_siphon_multiplier': siphon_multiplier,
                'premium_multiplier': premium_multiplier,
                'expected_total_eggs': expected_total,
                'actual_total_eggs': awarded_eggs,
                'multiplier_correct': multiplier_correct,
                'total_correct': total_correct
            }
            
            results.append(result)
        
        return {
            'test_name': 'Egging Power Multipliers',
            'results': results,
            'all_multipliers_correct': all(r['multiplier_correct'] for r in results),
            'all_totals_correct': all(r['total_correct'] for r in results)
        }
    
    def run_full_audit(self) -> dict:
        """Run complete economics audit"""
        print("🚀 Starting Complete Economics Audit...")
        print("="*60)
        
        audit_results = {
            'audit_timestamp': time.time(),
            'audit_summary': {},
            'detailed_results': {}
        }
        
        # Run all audits
        burnage_audit = self.audit_vps_burnage_calculations()
        siphon_audit = self.audit_vps_siphon_calculations()
        exchange_audit = self.audit_token_exchange_rates()
        egging_audit = self.audit_egging_power_multipliers()
        
        audit_results['detailed_results'] = {
            'vps_burnage': burnage_audit,
            'vps_siphon': siphon_audit,
            'exchange_rates': exchange_audit,
            'egging_multipliers': egging_audit
        }
        
        # Calculate summary
        all_tests_passed = (
            burnage_audit['all_correct'] and
            siphon_audit['all_siphon_rates_correct'] and
            siphon_audit['all_multipliers_correct'] and
            exchange_audit['all_rates_consistent'] and
            egging_audit['all_multipliers_correct'] and
            egging_audit['all_totals_correct']
        )
        
        audit_results['audit_summary'] = {
            'overall_status': 'PASS' if all_tests_passed else 'FAIL',
            'vps_burnage_calculations': 'PASS' if burnage_audit['all_correct'] else 'FAIL',
            'vps_siphon_rates': 'PASS' if siphon_audit['all_siphon_rates_correct'] else 'FAIL',
            'vps_siphon_multipliers': 'PASS' if siphon_audit['all_multipliers_correct'] else 'FAIL',
            'token_exchange_rates': 'PASS' if exchange_audit['all_rates_consistent'] else 'FAIL',
            'egging_multipliers': 'PASS' if egging_audit['all_multipliers_correct'] else 'FAIL',
            'egging_totals': 'PASS' if egging_audit['all_totals_correct'] else 'FAIL',
        }
        
        print("="*60)
        print("📊 AUDIT SUMMARY:")
        for test_name, status in audit_results['audit_summary'].items():
            status_icon = "✅" if status == 'PASS' else "❌"
            print(f"  {status_icon} {test_name}: {status}")
        
        overall_icon = "🎉" if all_tests_passed else "⚠️"
        print(f"\n{overall_icon} Overall Status: {audit_results['audit_summary']['overall_status']}")
        print("="*60)
        
        return audit_results


def main():
    """Main audit execution"""
    import time
    
    auditor = EconomicsAuditor()
    results = auditor.run_full_audit()
    
    # Save results to file
    output_file = os.path.join(os.path.dirname(__file__), 'economics_audit_results.json')
    with open(output_file, 'w') as f:
        json.dump(results, f, indent=2, default=str)
    
    print(f"📄 Detailed results saved to: {output_file}")
    
    # Return exit code based on audit results
    return 0 if results['audit_summary']['overall_status'] == 'PASS' else 1


if __name__ == "__main__":
    exit(main())