FROM node:24-alpine AS react
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/panel.jsx .
RUN npm run build

FROM mcr.microsoft.com/dotnet/sdk:10.0 AS build
WORKDIR /src
COPY Directory.Build.props Secunitec.slnx ./
COPY frontend/Panel.csproj frontend/
COPY gateway/Gateway.csproj gateway/
COPY services/identity/Identity.csproj services/identity/
COPY services/billing/Billing.csproj services/billing/
RUN dotnet restore
COPY . .
RUN dotnet publish gateway --no-restore -o /out/gateway && \
    dotnet publish services/identity --no-restore -o /out/identity && \
    dotnet publish services/billing --no-restore -o /out/billing && \
    dotnet publish frontend --no-restore -o /out/frontend

FROM mcr.microsoft.com/dotnet/aspnet:10.0 AS runtime
WORKDIR /app
USER $APP_UID

FROM runtime AS gateway
COPY --from=build /out/gateway .
ENTRYPOINT ["dotnet","Gateway.dll"]

FROM runtime AS identity
COPY --from=build /out/identity .
ENTRYPOINT ["dotnet","Identity.dll"]

FROM runtime AS billing
COPY --from=build /out/billing .
ENTRYPOINT ["dotnet","Billing.dll"]

FROM runtime AS frontend
COPY --from=build /out/frontend .
COPY --from=react /ui/dist wwwroot/
ENTRYPOINT ["dotnet","Panel.dll"]
