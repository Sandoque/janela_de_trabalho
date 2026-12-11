# Especificações do Janela de Trabalho

O projeto simula decisões de manter ou reagendar serviços externos a partir da previsão horária de chuva. As especificações descrevem o comportamento implementado e os critérios de aceite de cada etapa.

| Etapa | Spec | Artefato principal |
| --- | --- | --- |
| 1 | [Ingestão](ingestao.md) | Landing e tabelas Bronze |
| 2 | [Transformação](transformacao.md) | Silver horária e versionamento |
| 3 | [Indicadores Gold](gold.md) | Avaliações e métricas por prazo |
| 4 | [Validação INMET e custo](validacao-inmet.md) | Comparação pareada e simulação de perdas |
| 5 | [Painel](painel.md) | Dashboard Lakeview sobre as tabelas Gold |
| 6 | [Testes e aceite](testes.md) | Matriz de critérios, testes e execuções |

## Recorte de referência

São Paulo (`sp`), de 1 a 30 de setembro de 2026, das 8h às 12h em `America/Sao_Paulo`, limiar inclusivo de 2 mm e captura `setembro_2026_v1`. As contagens de aceite deste recorte servem como evidência de reprodução. As regras de grão, chave e qualidade do Job principal também valem para os demais intervalos suportados.

O Job do [bundle](../databricks.yml) executa cinco tarefas. O notebook do INMET roda separadamente após a Gold do recorte de referência. Os [resultados das execuções](../evidencias/setembro-2026/README.md#execuções-no-databricks) e o [CSV com os turnos](../evidencias/setembro-2026/turnos.csv) registram a amostra usada no estudo.
