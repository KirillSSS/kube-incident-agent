namespace IncidentAgent;

// T05.1 pilot settings, frozen for one run and recorded with its request profile.
internal static class InvestigationLimits
{
    internal const int Iterations = 12, Attempts = 16, Tools = 20, Operations = 60;
    internal const int Input = 60000, Output = 16000, Completion = 2000, Corrections = 2;
    internal const int WallSeconds = 180, AttemptSeconds = 45;
}
