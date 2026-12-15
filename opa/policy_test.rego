package secunitec.authz_test
import rego.v1
import data.secunitec.authz.allow

test_permissions if {
    every row in [
        ["Admin", "DELETE", ["api","facturas","1","anular"], "other", 25001, true],
        ["Facturador", "DELETE", ["api","facturas","1","anular"], "me", 25000, true],
        ["Facturador", "DELETE", ["api","facturas","1","anular"], "me", 25000.01, false],
        ["Facturador", "DELETE", ["api","facturas","1","anular"], "other", 1, false],
        ["Cliente", "GET", ["api","facturas","1"], "me", 1, true],
        ["Cliente", "GET", ["api","facturas","1"], "other", 1, false],
        ["Auditor", "GET", ["api","auditoria"], "", 0, true],
        ["Facturador", "GET", ["api","auditoria"], "", 0, false],
        ["Auditor", "POST", ["api","facturas"], "", 0, false],
        ["Cliente", "POST", ["api","facturas"], "", 0, false],
        ["Admin", "POST", ["api","unknown"], "", 0, false],
    ] {
        [role, method, path, owner, amount, expected] := row
        allow == expected with input as {
            "method": method, "path": path,
            "user": {"role": role, "sub": "me", "tenant_id": "HN"},
            "resource": {"owner_id": owner, "monto_lps": amount, "tenant_id": "HN"}
        }
    }
}
