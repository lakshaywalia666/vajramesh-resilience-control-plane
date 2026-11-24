{{- define "vajramesh.labels" -}}
app.kubernetes.io/part-of: vajramesh
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" }}
{{- end }}

{{- define "vajramesh.controlPlaneLabels" -}}
{{ include "vajramesh.labels" . }}
app.kubernetes.io/name: vajramesh-control-plane
{{- end }}

{{- define "vajramesh.opaLabels" -}}
{{ include "vajramesh.labels" . }}
app.kubernetes.io/name: vajramesh-opa
{{- end }}
