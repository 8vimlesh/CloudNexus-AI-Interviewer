FROM golang:1.25-bookworm AS build
RUN CGO_ENABLED=0 go install github.com/minio/minio@RELEASE.2025-09-07T16-13-09Z
FROM alpine:3.22
RUN mkdir /data && chown 10001 /data
COPY --from=build /go/bin/minio /usr/local/bin/minio
USER 10001
ENTRYPOINT ["minio"]
