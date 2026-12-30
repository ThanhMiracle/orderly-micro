{{- define "orderly.selector" -}}
app.kubernetes.io/name: {{ .name }}
app.kubernetes.io/instance: {{ .root.Release.Name }}
{{- end }}

{{- define "orderly.secret" -}}
valueFrom:
  secretKeyRef:
    name: {{ required "existingSecret is required" .root.Values.existingSecret }}
    key: {{ .key }}
{{- end }}

{{- define "orderly.image" -}}
{{- $image := .root.Values.image -}}
{{- $tag := get $image.tags .name | default $image.tag -}}
{{ printf "%s/%s:%s" (required "image.repository is required" $image.repository) .name (required "image tag is required" $tag) | quote }}
{{- end }}

{{- define "orderly.pod" -}}
automountServiceAccountToken: false
enableServiceLinks: false
{{- with .Values.imagePullSecrets }}
imagePullSecrets:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- end }}

