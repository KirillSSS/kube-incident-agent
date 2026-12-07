namespace IncidentAgent;

// Investigation budgets are fixed for a session and recorded in its start record.
internal static class InvestigationLimits
{
    internal const int ReducedInput = 4500, PilotInput = 12000, DevelopmentInput = 16000;
    internal const int Iterations = 12, Attempts = 16, Tools = 20, Operations = 60;
    internal const int Input = 60000, Output = 16000, Corrections = 2;
    internal const int HistoricalCompletion = 2000, PilotCompletion = 3000, PilotBudgetVersion = 2;
    internal const string QwenHighProfile = "development-qwen-high";
    internal const string QwenFinalProfile = "development-qwen-high-20k-final16k";
    internal const int QwenFinalBudgetVersion = 7, QwenFinalCompletion = 16000, QwenFinalOutput = 43600;
    internal const string SolProfile = "development-sol-medium", Sol20kProfile = "development-sol-medium-20k";
    internal const int Sol20kInput = 20000, Sol20kDispatchLimit = 5;
    internal const int DevelopmentCompletion = 6900, DevelopmentOutput = 34500;
    internal const int QwenHighBudgetVersion = 4, SolBudgetVersion = 5, Sol20kBudgetVersion = 6;
    internal const int WallSeconds = 180, AttemptSeconds = 45;

    internal static bool OrdinaryFits(int iteration, int attempts, int dispatchLimit, int estimate, int inputLimit,
        long input, long output, int completion, int outputLimit, long elapsedMs, Quota? quota = null, int? finalCompletion = null) =>
        iteration < Iterations && attempts + 2 <= Math.Min(Attempts, dispatchLimit) &&
        estimate <= inputLimit && input + estimate + inputLimit <= Input && output + completion + (finalCompletion ?? completion) <= outputLimit &&
        quota?.Insufficient(2, estimate + inputLimit + completion + (finalCompletion ?? completion)) != true &&
        elapsedMs <= (WallSeconds - 2 * AttemptSeconds - 3 * 8) * 1000;

    internal static int InputForProfile(string? profile) => profile switch
    {
        null or "free" or "paid" => PilotInput,
        "development-16k" or QwenHighProfile => DevelopmentInput,
        QwenFinalProfile => Sol20kInput,
        _ => throw new InvalidDataException()
    };
}
