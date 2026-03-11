"""Tests for inference rules module."""

import pytest
from pc_health_agent.inference.rules import (
    evaluate_disk_rules,
    evaluate_cpu_rules,
    evaluate_memory_rules,
    evaluate_battery_rules,
    evaluate_smart_rules,
    evaluate_gpu_rules,
)


class TestDiskRules:
    """Tests for disk space rules."""
    
    def test_critical_disk_full(self):
        # 99% full should be critical
        features = {"disk_percent_mean_5m": 99.0}
        result = evaluate_disk_rules(features)
        assert result.state == "CRITICAL"
        assert result.confidence == "HIGH"
    
    def test_warning_disk_high(self):
        # 95% full should be warning
        features = {"disk_percent_mean_5m": 95.0}
        result = evaluate_disk_rules(features)
        assert result.state == "WARNING"
    
    def test_info_disk_moderate(self):
        # 85% full should be info
        features = {"disk_percent_mean_5m": 85.0}
        result = evaluate_disk_rules(features)
        assert result.state == "INFO"
    
    def test_ok_disk_normal(self):
        # 50% full should be OK
        features = {"disk_percent_mean_5m": 50.0}
        result = evaluate_disk_rules(features)
        assert result.state == "OK"
    
    def test_empty_features(self):
        features = {}
        result = evaluate_disk_rules(features)
        assert result.state == "OK"


class TestCpuRules:
    """Tests for CPU rules."""
    
    def test_critical_cpu(self):
        # 95%+ average should be critical
        features = {"cpu_percent_total_mean_1h": 96.0}
        result = evaluate_cpu_rules(features)
        assert result.state == "CRITICAL"
    
    def test_warning_cpu(self):
        # 90%+ average should be warning
        features = {"cpu_percent_total_mean_1h": 91.0}
        result = evaluate_cpu_rules(features)
        assert result.state == "WARNING"
    
    def test_info_cpu(self):
        # 75%+ average should be info
        features = {"cpu_percent_total_mean_1h": 80.0}
        result = evaluate_cpu_rules(features)
        assert result.state == "INFO"
    
    def test_ok_cpu(self):
        features = {"cpu_percent_total_mean_1h": 30.0}
        result = evaluate_cpu_rules(features)
        assert result.state == "OK"


class TestMemoryRules:
    """Tests for memory rules."""
    
    def test_critical_memory(self):
        features = {"mem_percent_mean_5m": 96.0}
        result = evaluate_memory_rules(features)
        assert result.state == "CRITICAL"
    
    def test_warning_memory(self):
        features = {"mem_percent_mean_5m": 87.0}
        result = evaluate_memory_rules(features)
        assert result.state == "WARNING"
    
    def test_warning_swap(self):
        features = {"swap_percent_mean_5m": 55.0}
        result = evaluate_memory_rules(features)
        assert result.state == "WARNING"
    
    def test_ok_memory(self):
        features = {"mem_percent_mean_5m": 50.0, "swap_percent_mean_5m": 10.0}
        result = evaluate_memory_rules(features)
        assert result.state == "OK"


class TestBatteryRules:
    """Tests for battery rules."""
    
    def test_critical_battery_low(self):
        features = {"battery_percent_mean_5m": 8.0}
        result = evaluate_battery_rules(features)
        assert result.state == "CRITICAL"
    
    def test_warning_battery_low(self):
        features = {"battery_percent_mean_5m": 15.0}
        result = evaluate_battery_rules(features)
        assert result.state == "WARNING"
    
    def test_warning_rapid_drain(self):
        # Slope of -3 means losing 3% per time unit
        features = {"battery_percent_mean_5m": 50.0, "battery_percent_slope_1h": -3.0}
        result = evaluate_battery_rules(features)
        # Should trigger rapid drain warning
        assert "drain" in str(result.reasons).lower() or result.state in ("WARNING", "INFO")
    
    def test_ok_battery(self):
        features = {"battery_percent_mean_5m": 80.0}
        result = evaluate_battery_rules(features)
        assert result.state == "OK"


class TestSmartRules:
    """Tests for SMART disk health rules."""
    
    def test_critical_reallocated_sectors(self):
        features = {"reallocated_sector_ct_mean_5m": 150.0}
        result = evaluate_smart_rules(features)
        assert result.state == "CRITICAL"
        assert result.confidence == "HIGH"
    
    def test_warning_reallocated_sectors(self):
        features = {"reallocated_sector_ct_mean_5m": 10.0}
        result = evaluate_smart_rules(features)
        assert result.state == "WARNING"
    
    def test_critical_pending_sectors(self):
        features = {"current_pending_sector_mean_5m": 15.0}
        result = evaluate_smart_rules(features)
        assert result.state == "CRITICAL"
    
    def test_critical_nvme_wear(self):
        features = {"percentage_used_mean_5m": 96.0}
        result = evaluate_smart_rules(features)
        assert result.state == "CRITICAL"
    
    def test_warning_nvme_wear(self):
        features = {"percentage_used_mean_5m": 82.0}
        result = evaluate_smart_rules(features)
        assert result.state == "WARNING"
    
    def test_ok_smart(self):
        features = {
            "reallocated_sector_ct_mean_5m": 0.0,
            "current_pending_sector_mean_5m": 0.0,
            "percentage_used_mean_5m": 10.0,
        }
        result = evaluate_smart_rules(features)
        assert result.state == "OK"


class TestGpuRules:
    """Tests for GPU rules."""
    
    def test_critical_gpu_temp(self):
        features = {"gpu_temp_c_mean_5m": 97.0}
        result = evaluate_gpu_rules(features)
        assert result.state == "CRITICAL"
    
    def test_warning_gpu_temp(self):
        features = {"gpu_temp_c_mean_5m": 87.0}
        result = evaluate_gpu_rules(features)
        assert result.state == "WARNING"
    
    def test_warning_gpu_memory(self):
        features = {"gpu_mem_util_percent_mean_5m": 96.0}
        result = evaluate_gpu_rules(features)
        assert result.state == "WARNING"
    
    def test_ok_gpu(self):
        features = {
            "gpu_temp_c_mean_5m": 60.0,
            "gpu_mem_util_percent_mean_5m": 50.0,
        }
        result = evaluate_gpu_rules(features)
        assert result.state == "OK"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
