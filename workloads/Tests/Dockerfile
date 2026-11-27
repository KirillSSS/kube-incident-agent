FROM mcr.microsoft.com/dotnet/sdk:10.0@sha256:fe0fd4e93bd2fbb47c883b7a6369e5c8d3db8bf01cdc5981f6ee35fbdf3ff4fb AS build
WORKDIR /src
COPY workloads/ ./
RUN dotnet publish Api/Api.csproj -c Release -o /apps/api --nologo \
 && dotnet publish Backend/Backend.csproj -c Release -o /apps/backend --nologo \
 && dotnet publish Tests/Tests.csproj -c Release -o /tests --nologo
ENV DOTNET_EnableDiagnostics=0
USER 1654:1654
ENTRYPOINT ["dotnet", "/tests/Tests.dll"]
