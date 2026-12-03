namespace IncidentAgent;

// T05.1 pilot settings, frozen for one run and recorded with its request profile.
internal static class InvestigationLimits
{
    internal const int FreeInput = 4500, PaidInput = 12000;
    internal const int Iterations = 12, Attempts = 16, Tools = 20, Operations = 60;
    internal const int Input = 60000, Output = 16000, Completion = 2000, Corrections = 2;
    internal const int WallSeconds = 180, AttemptSeconds = 45;

    internal static int InputForProfile(string? profile) => profile switch
    {
        null or "free" => FreeInput,
        "paid" => PaidInput,
        _ => throw new InvalidDataException()
    };
}
