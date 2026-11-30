# Keep image history and published layer timestamps stable across clean local builds.
ARG SOURCE_DATE_EPOCH=0
FROM mcr.microsoft.com/dotnet/sdk:10.0@sha256:fe0fd4e93bd2fbb47c883b7a6369e5c8d3db8bf01cdc5981f6ee35fbdf3ff4fb AS build
WORKDIR /src
COPY Directory.Build.props ./
COPY Reader/ Reader/
RUN dotnet restore Reader --locked-mode && dotnet publish Reader --no-restore -c Release -o /out \
    && find /out -exec touch -d @0 {} +
FROM build AS test-build
COPY Tests/ Tests/
RUN dotnet restore Tests --locked-mode && dotnet publish Tests --no-restore -c Release -o /tests \
    && find /tests -exec touch -d @0 {} +

FROM mcr.microsoft.com/dotnet/aspnet:10.0@sha256:bfd912c83295ce66d4b706ebb8541b9f14259b0e76fbb88b2751f58ce2399d2e AS runtime-base
ENV ASPNETCORE_HTTP_PORTS=8080 DOTNET_EnableDiagnostics=0
USER 1654:1654

FROM runtime-base AS tests
COPY --from=test-build /tests/ /app/
WORKDIR /app
ENTRYPOINT ["dotnet","Tests.dll"]

FROM runtime-base
COPY --from=build /out/ /app/
WORKDIR /app
ENTRYPOINT ["dotnet","Reader.dll"]
