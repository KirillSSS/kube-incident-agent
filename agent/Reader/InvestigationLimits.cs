namespace IncidentAgent;

// Investigation budgets are fixed for a session and recorded in its start record.
internal static class InvestigationLimits
{
    internal const int ReducedInput = 4500, PilotInput = 12000;
    internal const int Iterations = 12, Attempts = 16, Tools = 20, Operations = 60;
    internal const int Input = 60000, Output = 16000, Corrections = 2;
    internal const int HistoricalCompletion = 2000, PilotCompletion = 3000, PilotBudgetVersion = 2;
    internal const int WallSeconds = 180, AttemptSeconds = 45;

    internal static int InputForProfile(string? profile) => profile switch
    {
        null or "free" or "paid" => PilotInput,
        _ => throw new InvalidDataException()
    };
}
