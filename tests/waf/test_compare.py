import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import compare


class ComparisonHelpers(unittest.TestCase):
    def test_rules_apache_and_json(self):
        raw = r'Access denied with code 403 [id "949110"] {"audit_data":{"messages":["[id \"941100\"]"],"engine_mode":"ENABLED"}} {"ruleId":"942100"}'
        evidence = compare.rules_summary(raw)
        self.assertTrue(evidence["xss_rule"])
        self.assertTrue(evidence["sqli_rule"])
        self.assertTrue(evidence["anomaly_rule"])
        self.assertTrue(evidence["access_denied_403"])
        self.assertEqual(evidence["engine_modes_logged"], ["ENABLED"])

    def test_rules_empty(self):
        evidence = compare.rules_summary("")
        self.assertEqual(evidence["rule_ids"], [])
        self.assertFalse(evidence["xss_rule"])
        self.assertFalse(evidence["access_denied_403"])

    def test_mib_and_p95(self):
        self.assertEqual(compare.mib("1GiB"), 1024)
        self.assertEqual(compare.mib("20MiB"), 20)
        self.assertAlmostEqual(compare.mib("1000kB"), 1000000 / 1024**2)
        self.assertEqual(compare.p95(list(range(1, 101))), 95)

    def test_local_port(self):
        svc = {"waf": {"ports": [{"target": 8080, "published": "8080", "host_ip": "127.0.0.1"}]}}
        self.assertEqual(compare.get_port(svc, "waf"), 8080)
        svc["waf"]["ports"][0]["host_ip"] = "0.0.0.0"
        with self.assertRaises(RuntimeError):
            compare.get_port(svc, "waf")

    def test_measure_and_report_with_mocked_io(self):
        # Datos sintéticos exclusivamente para verificar la lógica, nunca evidencia del WAF.
        def fake_compose(cwd, *args, **kwargs):
            if args[:2] == ("ps", "-q"):
                return args[2] + "\n"
            return '[id "941100"] [id "942100"] [id "949110"] Access denied with code 403'

        def fake_request(port, path="/", method="GET"):
            status = (401 if path.startswith("/api/") else
                      403 if method == "PUT" or "waf_test" in path else 200)
            return {"status": status, "latency_ms": 1.2,
                    "server_header_present": True, "server_header": "Apache",
                    "x_powered_by_present": False, "x_content_type_options": "nosniff",
                    "x_frame_options": "DENY", "csp_present": True, "trace_id": ""}

        def fake_monitor(cwd, mode, ids, stop, rows, errors):
            rows.extend({"mode": mode, "timestamp": "test", "service": service,
                         "cpu_pct": 0.1, "memory_mib": 10, "memory_pct": 0.1}
                        for service in ids)

        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(compare, "compose", side_effect=fake_compose), \
                patch.object(compare, "request", side_effect=fake_request), \
                patch.object(compare, "monitor", side_effect=fake_monitor), \
                patch.object(compare.time, "sleep"):
            output = Path(tmp)
            result = compare.measure(output, 8080, "On", 10, 0.5, 10, output)
            self.assertTrue(result["pass"])
            self.assertEqual(result["benchmark"]["http_200"], 10)
            compare.report(output, [result], 0.5, 10)
            self.assertTrue((output / "On-pruebas.csv").exists())
            self.assertIn("On: OK", (output / "informe.md").read_text())

    def test_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "rows.csv"
            compare.write_csv(out, [{"status": 200, "latency": 2}])
            self.assertEqual(out.read_text().splitlines(), ["status,latency", "200,2"])


if __name__ == "__main__":
    unittest.main()
