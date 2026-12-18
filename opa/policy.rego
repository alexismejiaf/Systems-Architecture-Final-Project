package secunitec.authz

import rego.v1

default allow := false

reason := "permitido_por_politica" if allow
else := "monto_supera_limite_facturador" if {
    input.method == "DELETE"
    input.user.role == "Facturador"
    input.resource.monto_lps > 25000
}
else := "denegado_por_politica_rbac_abac"

allow if {
    input.method == "POST"
    input.path == ["api", "facturas"]
    input.user.role in {"Admin", "Facturador"}
}

allow if {
    input.method == "GET"
    input.path == ["api", "auditoria"]
    input.user.role in {"Admin", "Auditor"}
}

same_tenant if {
    input.user.tenant_id == input.resource.tenant_id
}

allow if {
    input.method == "GET"
    ["api", "facturas", _] = input.path
    same_tenant
    can_read
}

can_read if input.user.role in {"Admin", "Auditor", "Facturador"}

can_read if {
    input.user.role == "Cliente"
    input.user.sub == input.resource.owner_id
}

allow if {
    input.method == "DELETE"
    ["api", "facturas", _, "anular"] = input.path
    same_tenant
    can_cancel
}

can_cancel if input.user.role == "Admin"

can_cancel if {
    input.user.role == "Facturador"
    input.user.sub == input.resource.owner_id
    input.resource.monto_lps > 0
    input.resource.monto_lps <= 25000
}

allow if {
    input.method == "GET"
    input.path == ["api", "facturas"]
    input.user.role in {"Admin", "Auditor", "Facturador", "Cliente"}
}
